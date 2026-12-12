-- ============================================================================
-- VELZORA — 0004_checkout_and_payments.sql
-- Checkout metadata, shipping methods, COD support, idempotent Razorpay
-- webhook processing, and atomic stock decrement-on-confirmation /
-- restore-on-failure-or-cancellation SQL functions.
-- ============================================================================

-- ----------------------------------------------------------------------------
-- 1. Extend public.orders for checkout & payment reconciliation
-- ----------------------------------------------------------------------------
ALTER TABLE public.orders
  ADD COLUMN IF NOT EXISTS shipping_method text NOT NULL DEFAULT 'standard',
  ADD COLUMN IF NOT EXISTS payment_method text NOT NULL DEFAULT 'razorpay',
  ADD COLUMN IF NOT EXISTS customer_name text,
  ADD COLUMN IF NOT EXISTS customer_email text,
  ADD COLUMN IF NOT EXISTS customer_phone text,
  ADD COLUMN IF NOT EXISTS stock_decremented boolean NOT NULL DEFAULT false,
  ADD COLUMN IF NOT EXISTS confirmation_email_sent_at timestamptz;

DO $$ BEGIN
  ALTER TABLE public.orders
    ADD CONSTRAINT chk_orders_shipping_method
    CHECK (shipping_method IN ('standard', 'express'));
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

DO $$ BEGIN
  ALTER TABLE public.orders
    ADD CONSTRAINT chk_orders_payment_method
    CHECK (payment_method IN ('razorpay', 'cod'));
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

-- ----------------------------------------------------------------------------
-- 2. Webhook idempotency table (stores every processed Razorpay webhook event)
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.webhook_events (
  event_key text PRIMARY KEY,
  event_type text NOT NULL,
  provider_order_id text,
  provider_payment_id text,
  order_id uuid REFERENCES public.orders(id) ON DELETE SET NULL,
  payload jsonb NOT NULL,
  processed_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_webhook_events_order ON public.webhook_events(order_id);

ALTER TABLE public.webhook_events ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "Admins read webhook events" ON public.webhook_events;
CREATE POLICY "Admins read webhook events"
  ON public.webhook_events FOR SELECT
  USING (public.is_admin());

-- ----------------------------------------------------------------------------
-- 3. Authoritative Checkout Order Creation
-- Recalculates subtotal, coupon discount, shipping method fee, GST breakdown,
-- and grand total strictly from database records.
-- - For COD: sets initial status per config ('confirmed' or 'pending_payment')
--   with payment_status = 'pending' (displayed as "COD - unpaid"), decrements
--   stock atomically, and writes an initial COD payment attempt record.
-- - For Razorpay: creates order in 'pending_payment' / 'pending' without
--   prematurely decrementing stock until payment confirmation.
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.create_checkout_order_atomic(
  p_user_id uuid,
  p_items jsonb,
  p_shipping_address jsonb,
  p_billing_address jsonb DEFAULT NULL,
  p_customer_name text DEFAULT NULL,
  p_customer_email text DEFAULT NULL,
  p_customer_phone text DEFAULT NULL,
  p_customer_gstin text DEFAULT NULL,
  p_coupon_code text DEFAULT NULL,
  p_shipping_method text DEFAULT 'standard',
  p_payment_method text DEFAULT 'razorpay',
  p_cod_initial_status public.order_status DEFAULT 'confirmed',
  p_cod_max_amount numeric DEFAULT NULL,
  p_currency char(3) DEFAULT 'INR',
  p_locale text DEFAULT 'en-IN',
  p_notes text DEFAULT NULL
)
RETURNS public.orders
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
  v_order public.orders;
  v_item jsonb;
  v_variant_id uuid;
  v_qty integer;
  v_variant record;
  v_unit_price numeric(12, 2);
  v_line_total numeric(12, 2);
  v_line_tax numeric(12, 2);
  v_subtotal numeric(12, 2) := 0;
  v_tax_total numeric(12, 2) := 0;
  v_discount numeric(12, 2) := 0;
  v_shipping numeric(12, 2) := 0;
  v_total numeric(12, 2) := 0;
  v_coupon public.coupons;
  v_order_number text;
  v_ship_state text;
  v_is_intra_state boolean := false;
  v_cgst numeric(12, 2) := 0;
  v_sgst numeric(12, 2) := 0;
  v_igst numeric(12, 2) := 0;
  v_order_status public.order_status := 'pending_payment';
  v_stock_decremented boolean := false;
BEGIN
  IF p_user_id IS NULL THEN
    RAISE EXCEPTION 'Authenticated user_id is required.';
  END IF;

  IF p_shipping_method NOT IN ('standard', 'express') THEN
    RAISE EXCEPTION 'Unsupported shipping method: %', p_shipping_method;
  END IF;

  IF p_payment_method NOT IN ('razorpay', 'cod') THEN
    RAISE EXCEPTION 'Unsupported payment method: %', p_payment_method;
  END IF;

  IF p_items IS NULL OR jsonb_typeof(p_items) <> 'array' OR jsonb_array_length(p_items) = 0 THEN
    RAISE EXCEPTION 'Order must contain at least one item.';
  END IF;

  -- Pass 1: Lock inventory rows FOR UPDATE and calculate authoritative totals
  FOR v_item IN SELECT * FROM jsonb_array_elements(p_items)
  LOOP
    v_variant_id := (v_item->>'variant_id')::uuid;
    v_qty := (v_item->>'quantity')::integer;

    IF v_qty IS NULL OR v_qty <= 0 OR v_qty > 10 THEN
      RAISE EXCEPTION 'Invalid quantity for variant %', v_variant_id;
    END IF;

    SELECT
      pv.id AS variant_id,
      pv.product_id,
      pv.sku,
      pv.size,
      pv.color,
      pv.price_override,
      p.name AS product_name,
      p.brand,
      p.price AS product_price,
      p.hsn_code,
      p.gst_rate_percent,
      p.is_active AS product_active,
      pv.is_active AS variant_active,
      inv.quantity AS available_stock
    INTO v_variant
    FROM public.product_variants pv
    JOIN public.products p ON p.id = pv.product_id
    JOIN public.inventory inv ON inv.variant_id = pv.id
    WHERE pv.id = v_variant_id
    FOR UPDATE OF inv;

    IF NOT FOUND OR NOT v_variant.product_active OR NOT v_variant.variant_active THEN
      RAISE EXCEPTION 'Variant % is unavailable.', v_variant_id;
    END IF;

    IF v_variant.available_stock < v_qty THEN
      RAISE EXCEPTION 'Insufficient stock for % (%).', v_variant.product_name, v_variant.sku;
    END IF;

    v_unit_price := COALESCE(v_variant.price_override, v_variant.product_price);
    v_line_total := round(v_unit_price * v_qty, 2);
    v_line_tax := round(
      v_line_total - (v_line_total / (1 + (v_variant.gst_rate_percent / 100.0))),
      2
    );

    v_subtotal := v_subtotal + v_line_total;
    v_tax_total := v_tax_total + v_line_tax;
  END LOOP;

  -- Optional coupon validation & atomic usage increment
  IF p_coupon_code IS NOT NULL AND length(trim(p_coupon_code)) > 0 THEN
    SELECT * INTO v_coupon
    FROM public.coupons
    WHERE upper(code) = upper(trim(p_coupon_code))
      AND is_active = true
      AND (starts_at IS NULL OR starts_at <= now())
      AND (expires_at IS NULL OR expires_at > now())
      AND (usage_limit IS NULL OR used_count < usage_limit)
    FOR UPDATE;

    IF NOT FOUND THEN
      RAISE EXCEPTION 'Coupon code % is invalid or expired.', p_coupon_code;
    END IF;

    IF v_subtotal < v_coupon.min_order_amount THEN
      RAISE EXCEPTION 'Order subtotal does not meet minimum amount for coupon %.', p_coupon_code;
    END IF;

    IF v_coupon.discount_type = 'percent' THEN
      v_discount := round(v_subtotal * (v_coupon.discount_value / 100.0), 2);
    ELSE
      v_discount := v_coupon.discount_value;
    END IF;

    IF v_coupon.max_discount_amount IS NOT NULL THEN
      v_discount := LEAST(v_discount, v_coupon.max_discount_amount);
    END IF;
    v_discount := LEAST(v_discount, v_subtotal);

    UPDATE public.coupons
    SET used_count = used_count + 1
    WHERE id = v_coupon.id;
  END IF;

  -- Shipping method rules
  IF p_shipping_method = 'express' THEN
    v_shipping := 249;
  ELSE
    IF (v_subtotal - v_discount) >= 2999 THEN
      v_shipping := 0;
    ELSE
      v_shipping := 149;
    END IF;
  END IF;

  v_total := GREATEST(0, round(v_subtotal - v_discount + v_shipping, 2));

  IF p_payment_method = 'cod' AND p_cod_max_amount IS NOT NULL AND v_total > p_cod_max_amount THEN
    RAISE EXCEPTION 'Cash on Delivery is unavailable for orders above %.', p_cod_max_amount;
  END IF;

  IF p_payment_method = 'cod' THEN
    IF p_cod_initial_status NOT IN ('confirmed', 'pending_payment') THEN
      v_order_status := 'confirmed';
    ELSE
      v_order_status := p_cod_initial_status;
    END IF;
    v_stock_decremented := true;
  ELSE
    v_order_status := 'pending_payment';
    v_stock_decremented := false;
  END IF;

  v_ship_state := lower(COALESCE(p_shipping_address->>'state', ''));
  v_is_intra_state := v_ship_state = 'maharashtra';
  IF v_is_intra_state THEN
    v_cgst := round(v_tax_total / 2.0, 2);
    v_sgst := round(v_tax_total - v_cgst, 2);
  ELSE
    v_igst := v_tax_total;
  END IF;

  v_order_number := 'VLZ-' || to_char(now(), 'YYYYMMDD') || '-' || upper(substr(replace(gen_random_uuid()::text, '-', ''), 1, 6));

  INSERT INTO public.orders (
    order_number,
    user_id,
    status,
    payment_status,
    shipping_method,
    payment_method,
    customer_name,
    customer_email,
    customer_phone,
    stock_decremented,
    currency,
    locale,
    subtotal_amount,
    discount_amount,
    shipping_amount,
    tax_rate_percent,
    tax_amount,
    cgst_amount,
    sgst_amount,
    igst_amount,
    total_amount,
    customer_gstin,
    coupon_code,
    shipping_address,
    billing_address,
    notes
  )
  VALUES (
    v_order_number,
    p_user_id,
    v_order_status,
    'pending',
    p_shipping_method,
    p_payment_method,
    NULLIF(trim(COALESCE(p_customer_name, '')), ''),
    NULLIF(trim(COALESCE(p_customer_email, '')), ''),
    NULLIF(trim(COALESCE(p_customer_phone, '')), ''),
    v_stock_decremented,
    p_currency,
    p_locale,
    v_subtotal,
    v_discount,
    v_shipping,
    CASE WHEN (v_subtotal - v_tax_total) > 0 THEN round((v_tax_total / (v_subtotal - v_tax_total)) * 100.0, 2) ELSE 0 END,
    v_tax_total,
    v_cgst,
    v_sgst,
    v_igst,
    v_total,
    NULLIF(trim(COALESCE(p_customer_gstin, '')), ''),
    v_coupon.code,
    p_shipping_address,
    COALESCE(p_billing_address, p_shipping_address),
    p_notes
  )
  RETURNING * INTO v_order;

  -- Pass 2: Insert order_items and (for COD) atomically decrement inventory on confirmation
  FOR v_item IN SELECT * FROM jsonb_array_elements(p_items)
  LOOP
    v_variant_id := (v_item->>'variant_id')::uuid;
    v_qty := (v_item->>'quantity')::integer;

    IF v_stock_decremented THEN
      PERFORM public.decrement_inventory_atomic(v_variant_id, v_qty);
    END IF;

    SELECT
      pv.id AS variant_id,
      pv.product_id,
      pv.sku,
      pv.size,
      pv.color,
      pv.price_override,
      p.name AS product_name,
      p.brand,
      p.price AS product_price,
      p.hsn_code,
      p.gst_rate_percent
    INTO v_variant
    FROM public.product_variants pv
    JOIN public.products p ON p.id = pv.product_id
    WHERE pv.id = v_variant_id;

    v_unit_price := COALESCE(v_variant.price_override, v_variant.product_price);
    v_line_total := round(v_unit_price * v_qty, 2);
    v_line_tax := round(
      v_line_total - (v_line_total / (1 + (v_variant.gst_rate_percent / 100.0))),
      2
    );

    INSERT INTO public.order_items (
      order_id,
      product_id,
      variant_id,
      product_name,
      brand,
      sku,
      size,
      color,
      hsn_code,
      tax_rate_percent,
      tax_amount,
      unit_price,
      quantity,
      line_total
    )
    VALUES (
      v_order.id,
      v_variant.product_id,
      v_variant.variant_id,
      v_variant.product_name,
      v_variant.brand,
      v_variant.sku,
      v_variant.size,
      v_variant.color,
      v_variant.hsn_code,
      v_variant.gst_rate_percent,
      v_line_tax,
      v_unit_price,
      v_qty,
      v_line_total
    );
  END LOOP;

  IF p_payment_method = 'cod' THEN
    INSERT INTO public.payments (
      order_id,
      user_id,
      provider,
      amount,
      currency,
      status,
      method,
      raw_payload
    )
    VALUES (
      v_order.id,
      p_user_id,
      'cod',
      v_total,
      p_currency,
      'pending',
      'cod',
      jsonb_build_object('cod_status', 'COD - unpaid', 'initial_order_status', v_order_status)
    );
  END IF;

  RETURN v_order;
END;
$$;

-- ----------------------------------------------------------------------------
-- 4. Atomic Order Confirmation on Razorpay Webhook (`payment.captured`)
-- Idempotently marks the order confirmed/captured, stores payment attempt, and
-- decrements inventory atomically once.
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.confirm_order_payment_atomic(
  p_order_id uuid,
  p_provider_order_id text,
  p_provider_payment_id text,
  p_provider_signature text DEFAULT NULL,
  p_method text DEFAULT NULL,
  p_raw_payload jsonb DEFAULT NULL
)
RETURNS public.orders
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
  v_order public.orders;
  v_item record;
  v_existing_payment_id uuid;
BEGIN
  SELECT * INTO v_order
  FROM public.orders
  WHERE id = p_order_id
  FOR UPDATE;

  IF NOT FOUND THEN
    RAISE EXCEPTION 'Order % not found.', p_order_id;
  END IF;

  -- Atomically decrement stock once on confirmation
  IF NOT v_order.stock_decremented THEN
    FOR v_item IN
      SELECT variant_id, quantity
      FROM public.order_items
      WHERE order_id = p_order_id
    LOOP
      PERFORM public.decrement_inventory_atomic(v_item.variant_id, v_item.quantity);
    END LOOP;
  END IF;

  UPDATE public.orders
  SET
    status = CASE
      WHEN status IN ('pending_payment', 'confirmed') THEN 'confirmed'
      ELSE status
    END,
    payment_status = 'captured',
    stock_decremented = true
  WHERE id = p_order_id
  RETURNING * INTO v_order;

  -- Upsert payment record cleanly without duplicating identical provider_payment_id
  SELECT id INTO v_existing_payment_id
  FROM public.payments
  WHERE provider_payment_id = p_provider_payment_id
  LIMIT 1;

  IF v_existing_payment_id IS NULL THEN
    SELECT id INTO v_existing_payment_id
    FROM public.payments
    WHERE order_id = p_order_id
      AND provider = 'razorpay'
      AND provider_order_id = p_provider_order_id
      AND provider_payment_id IS NULL
    ORDER BY created_at DESC
    LIMIT 1;
  END IF;

  IF v_existing_payment_id IS NOT NULL THEN
    UPDATE public.payments
    SET
      provider_payment_id = COALESCE(provider_payment_id, p_provider_payment_id),
      provider_signature = COALESCE(p_provider_signature, provider_signature),
      method = COALESCE(p_method, method),
      status = 'captured',
      raw_payload = COALESCE(p_raw_payload, raw_payload)
    WHERE id = v_existing_payment_id;
  ELSE
    INSERT INTO public.payments (
      order_id,
      user_id,
      provider,
      provider_order_id,
      provider_payment_id,
      provider_signature,
      amount,
      currency,
      status,
      method,
      raw_payload
    )
    VALUES (
      p_order_id,
      v_order.user_id,
      'razorpay',
      p_provider_order_id,
      p_provider_payment_id,
      p_provider_signature,
      v_order.total_amount,
      v_order.currency,
      'captured',
      p_method,
      p_raw_payload
    );
  END IF;

  RETURN v_order;
END;
$$;

-- ----------------------------------------------------------------------------
-- 5. Atomic Payment Failure / Order Cancellation + Stock Restoration
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.record_payment_failure_atomic(
  p_order_id uuid,
  p_provider_order_id text DEFAULT NULL,
  p_provider_payment_id text DEFAULT NULL,
  p_method text DEFAULT NULL,
  p_raw_payload jsonb DEFAULT NULL,
  p_mark_cancelled boolean DEFAULT false
)
RETURNS public.orders
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
  v_order public.orders;
  v_item record;
  v_existing_payment_id uuid;
BEGIN
  SELECT * INTO v_order
  FROM public.orders
  WHERE id = p_order_id
  FOR UPDATE;

  IF NOT FOUND THEN
    RAISE EXCEPTION 'Order % not found.', p_order_id;
  END IF;

  -- Never downgrade already-captured or refunded orders on stale failure events
  IF v_order.payment_status IN ('captured', 'refunded') THEN
    RETURN v_order;
  END IF;

  IF v_order.stock_decremented THEN
    FOR v_item IN
      SELECT variant_id, quantity
      FROM public.order_items
      WHERE order_id = p_order_id
    LOOP
      PERFORM public.restore_inventory_atomic(v_item.variant_id, v_item.quantity);
    END LOOP;
  END IF;

  IF p_mark_cancelled AND v_order.status <> 'cancelled' AND v_order.coupon_code IS NOT NULL THEN
    UPDATE public.coupons
    SET used_count = GREATEST(0, used_count - 1)
    WHERE upper(code) = upper(v_order.coupon_code);
  END IF;

  UPDATE public.orders
  SET
    payment_status = 'failed',
    status = CASE
      WHEN p_mark_cancelled THEN 'cancelled'
      ELSE status
    END,
    stock_decremented = false
  WHERE id = p_order_id
  RETURNING * INTO v_order;

  IF p_provider_payment_id IS NOT NULL THEN
    SELECT id INTO v_existing_payment_id
    FROM public.payments
    WHERE provider_payment_id = p_provider_payment_id
    LIMIT 1;
  END IF;

  IF v_existing_payment_id IS NOT NULL THEN
    UPDATE public.payments
    SET
      status = 'failed',
      method = COALESCE(p_method, method),
      raw_payload = COALESCE(p_raw_payload, raw_payload)
    WHERE id = v_existing_payment_id;
  ELSE
    INSERT INTO public.payments (
      order_id,
      user_id,
      provider,
      provider_order_id,
      provider_payment_id,
      amount,
      currency,
      status,
      method,
      raw_payload
    )
    VALUES (
      p_order_id,
      v_order.user_id,
      CASE WHEN v_order.payment_method = 'cod' THEN 'cod' ELSE 'razorpay' END,
      p_provider_order_id,
      p_provider_payment_id,
      v_order.total_amount,
      v_order.currency,
      'failed',
      p_method,
      p_raw_payload
    );
  END IF;

  RETURN v_order;
END;
$$;

-- ----------------------------------------------------------------------------
-- 6. Atomic Refund Processing + Stock Restoration
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.record_order_refund_atomic(
  p_order_id uuid,
  p_provider_payment_id text DEFAULT NULL,
  p_raw_payload jsonb DEFAULT NULL
)
RETURNS public.orders
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
  v_order public.orders;
  v_item record;
BEGIN
  SELECT * INTO v_order
  FROM public.orders
  WHERE id = p_order_id
  FOR UPDATE;

  IF NOT FOUND THEN
    RAISE EXCEPTION 'Order % not found.', p_order_id;
  END IF;

  IF v_order.stock_decremented THEN
    FOR v_item IN
      SELECT variant_id, quantity
      FROM public.order_items
      WHERE order_id = p_order_id
    LOOP
      PERFORM public.restore_inventory_atomic(v_item.variant_id, v_item.quantity);
    END LOOP;
  END IF;

  UPDATE public.orders
  SET
    payment_status = 'refunded',
    status = 'refunded',
    stock_decremented = false
  WHERE id = p_order_id
  RETURNING * INTO v_order;

  IF p_provider_payment_id IS NOT NULL THEN
    UPDATE public.payments
    SET
      status = 'refunded',
      raw_payload = COALESCE(p_raw_payload, raw_payload)
    WHERE provider_payment_id = p_provider_payment_id;
  ELSE
    UPDATE public.payments
    SET
      status = 'refunded',
      raw_payload = COALESCE(p_raw_payload, raw_payload)
    WHERE order_id = p_order_id
      AND status = 'captured';
  END IF;

  RETURN v_order;
END;
$$;

REVOKE ALL ON FUNCTION public.create_checkout_order_atomic(
  uuid, jsonb, jsonb, jsonb, text, text, text, text, text, text, text, public.order_status, numeric, char, text, text
) FROM PUBLIC;
REVOKE ALL ON FUNCTION public.confirm_order_payment_atomic(
  uuid, text, text, text, text, jsonb
) FROM PUBLIC;
REVOKE ALL ON FUNCTION public.record_payment_failure_atomic(
  uuid, text, text, text, jsonb, boolean
) FROM PUBLIC;
REVOKE ALL ON FUNCTION public.record_order_refund_atomic(
  uuid, text, jsonb
) FROM PUBLIC;

GRANT EXECUTE ON FUNCTION public.create_checkout_order_atomic(
  uuid, jsonb, jsonb, jsonb, text, text, text, text, text, text, text, public.order_status, numeric, char, text, text
) TO service_role;
GRANT EXECUTE ON FUNCTION public.confirm_order_payment_atomic(
  uuid, text, text, text, text, jsonb
) TO service_role;
GRANT EXECUTE ON FUNCTION public.record_payment_failure_atomic(
  uuid, text, text, text, jsonb, boolean
) TO service_role;
GRANT EXECUTE ON FUNCTION public.record_order_refund_atomic(
  uuid, text, jsonb
) TO service_role;
