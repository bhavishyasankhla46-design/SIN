-- ============================================================================
-- VELZORA — 0003_functions.sql
-- Secure SQL functions for atomic inventory control and authoritative
-- server-side order creation.
-- ============================================================================

-- ----------------------------------------------------------------------------
-- 1. Atomic Stock Decrement
-- Locks the inventory row FOR UPDATE so concurrent checkouts cannot oversell.
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.decrement_inventory_atomic(
  p_variant_id uuid,
  p_quantity integer
)
RETURNS integer
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
  v_remaining integer;
BEGIN
  IF p_quantity IS NULL OR p_quantity <= 0 THEN
    RAISE EXCEPTION 'Quantity must be positive.';
  END IF;

  UPDATE public.inventory
  SET quantity = quantity - p_quantity
  WHERE variant_id = p_variant_id
    AND quantity >= p_quantity
  RETURNING quantity INTO v_remaining;

  IF NOT FOUND THEN
    RAISE EXCEPTION 'Insufficient stock for variant %', p_variant_id;
  END IF;

  RETURN v_remaining;
END;
$$;

-- ----------------------------------------------------------------------------
-- 2. Atomic Stock Restoration (for cancelled/failed orders)
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.restore_inventory_atomic(
  p_variant_id uuid,
  p_quantity integer
)
RETURNS integer
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
  v_updated integer;
BEGIN
  IF p_quantity IS NULL OR p_quantity <= 0 THEN
    RAISE EXCEPTION 'Quantity must be positive.';
  END IF;

  UPDATE public.inventory
  SET quantity = quantity + p_quantity
  WHERE variant_id = p_variant_id
  RETURNING quantity INTO v_updated;

  IF NOT FOUND THEN
    RAISE EXCEPTION 'Inventory record not found for variant %', p_variant_id;
  END IF;

  RETURN v_updated;
END;
$$;

-- ----------------------------------------------------------------------------
-- 3. Authoritative Atomic Order Creation
-- Calculates subtotal, GST tax breakdown, discount, and shipping solely from
-- database product prices, decrements stock atomically, and writes order rows.
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.create_order_atomic(
  p_user_id uuid,
  p_items jsonb,
  p_shipping_address jsonb,
  p_billing_address jsonb DEFAULT NULL,
  p_customer_gstin text DEFAULT NULL,
  p_coupon_code text DEFAULT NULL,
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
BEGIN
  IF p_user_id IS NULL THEN
    RAISE EXCEPTION 'Authenticated user_id is required.';
  END IF;

  IF p_items IS NULL OR jsonb_typeof(p_items) <> 'array' OR jsonb_array_length(p_items) = 0 THEN
    RAISE EXCEPTION 'Order must contain at least one item.';
  END IF;

  -- First pass: lock rows, validate stock, and calculate authoritative totals
  FOR v_item IN SELECT * FROM jsonb_array_elements(p_items)
  LOOP
    v_variant_id := (v_item->>'variant_id')::uuid;
    v_qty := (v_item->>'quantity')::integer;

    IF v_qty IS NULL OR v_qty <= 0 OR v_qty > 20 THEN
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
    -- Prices are GST-inclusive in Indian B2C retail; back-calculate tax component
    v_line_tax := round(
      v_line_total - (v_line_total / (1 + (v_variant.gst_rate_percent / 100.0))),
      2
    );

    v_subtotal := v_subtotal + v_line_total;
    v_tax_total := v_tax_total + v_line_tax;
  END LOOP;

  -- Optional coupon validation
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

  -- Shipping rule for INR (complimentary above ₹2,999)
  IF (v_subtotal - v_discount) >= 2999 THEN
    v_shipping := 0;
  ELSE
    v_shipping := 149;
  END IF;

  v_total := GREATEST(0, round(v_subtotal - v_discount + v_shipping, 2));

  -- Intra-state vs inter-state GST split placeholder (Maharashtra seller origin example)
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
    'pending_payment',
    'pending',
    p_currency,
    p_locale,
    v_subtotal,
    v_discount,
    v_shipping,
    CASE WHEN v_subtotal > 0 THEN round((v_tax_total / (v_subtotal - v_tax_total)) * 100.0, 2) ELSE 0 END,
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

  -- Second pass: decrement stock atomically & insert order_items
  FOR v_item IN SELECT * FROM jsonb_array_elements(p_items)
  LOOP
    v_variant_id := (v_item->>'variant_id')::uuid;
    v_qty := (v_item->>'quantity')::integer;

    PERFORM public.decrement_inventory_atomic(v_variant_id, v_qty);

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

  RETURN v_order;
END;
$$;

REVOKE ALL ON FUNCTION public.decrement_inventory_atomic(uuid, integer) FROM PUBLIC;
REVOKE ALL ON FUNCTION public.restore_inventory_atomic(uuid, integer) FROM PUBLIC;
REVOKE ALL ON FUNCTION public.create_order_atomic(uuid, jsonb, jsonb, jsonb, text, text, char, text, text) FROM PUBLIC;

GRANT EXECUTE ON FUNCTION public.decrement_inventory_atomic(uuid, integer) TO service_role;
GRANT EXECUTE ON FUNCTION public.restore_inventory_atomic(uuid, integer) TO service_role;
GRANT EXECUTE ON FUNCTION public.create_order_atomic(uuid, jsonb, jsonb, jsonb, text, text, char, text, text) TO service_role;
