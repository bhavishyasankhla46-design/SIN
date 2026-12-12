-- ============================================================================
-- VELZORA — 0005_orders_admin_and_banners.sql
-- Order lifecycle timeline statuses, status history log, cancellation &
-- return request fields, promotional banners table, and admin security policies.
-- ============================================================================

-- ----------------------------------------------------------------------------
-- 1. Extend public.order_status enum for full tracking timeline
-- ----------------------------------------------------------------------------
ALTER TYPE public.order_status ADD VALUE IF NOT EXISTS 'out_for_delivery';
ALTER TYPE public.order_status ADD VALUE IF NOT EXISTS 'returned';

-- ----------------------------------------------------------------------------
-- 2. Extend public.orders for tracking, delivery, cancellation requests & refunds
-- ----------------------------------------------------------------------------
ALTER TABLE public.orders
  ADD COLUMN IF NOT EXISTS tracking_carrier text,
  ADD COLUMN IF NOT EXISTS delivered_at timestamptz,
  ADD COLUMN IF NOT EXISTS cancel_status text NOT NULL DEFAULT 'none',
  ADD COLUMN IF NOT EXISTS cancel_reason text,
  ADD COLUMN IF NOT EXISTS cancel_requested_at timestamptz,
  ADD COLUMN IF NOT EXISTS cancelled_at timestamptz,
  ADD COLUMN IF NOT EXISTS cancel_admin_note text;

DO $$ BEGIN
  ALTER TABLE public.orders
    ADD CONSTRAINT chk_orders_cancel_status
    CHECK (cancel_status IN ('none', 'requested', 'approved', 'rejected'));
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

-- ----------------------------------------------------------------------------
-- 3. public.order_status_history (audit log & tracking timeline events)
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.order_status_history (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  order_id uuid NOT NULL REFERENCES public.orders(id) ON DELETE CASCADE,
  previous_status text,
  new_status text NOT NULL,
  changed_by uuid REFERENCES public.profiles(id) ON DELETE SET NULL,
  actor_role text NOT NULL DEFAULT 'system' CHECK (actor_role IN ('customer', 'admin', 'webhook', 'system')),
  note text,
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_order_status_history_order
  ON public.order_status_history(order_id, created_at ASC);

ALTER TABLE public.order_status_history ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "Customers read own order history" ON public.order_status_history;
CREATE POLICY "Customers read own order history"
  ON public.order_status_history FOR SELECT
  USING (
    EXISTS (
      SELECT 1 FROM public.orders o
      WHERE o.id = order_id AND (o.user_id = auth.uid() OR public.is_admin())
    )
  );

DROP POLICY IF EXISTS "Admins manage order history" ON public.order_status_history;
CREATE POLICY "Admins manage order history"
  ON public.order_status_history FOR ALL
  USING (public.is_admin())
  WITH CHECK (public.is_admin());

-- ----------------------------------------------------------------------------
-- 4. public.promotional_banners (Admin-managed homepage promotional banners)
-- ----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.promotional_banners (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  eyebrow text NOT NULL,
  title text NOT NULL,
  description text NOT NULL,
  cta_label text NOT NULL,
  cta_href text NOT NULL,
  image_url text NOT NULL,
  image_alt text NOT NULL,
  theme text NOT NULL DEFAULT 'dark' CHECK (theme IN ('dark', 'light')),
  sort_order integer NOT NULL DEFAULT 0,
  is_active boolean NOT NULL DEFAULT true,
  is_demo boolean NOT NULL DEFAULT true,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_promotional_banners_active_sort
  ON public.promotional_banners(is_active, sort_order);

DROP TRIGGER IF EXISTS trg_promotional_banners_updated_at ON public.promotional_banners;
CREATE TRIGGER trg_promotional_banners_updated_at
  BEFORE UPDATE ON public.promotional_banners
  FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

ALTER TABLE public.promotional_banners ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "Public reads active promotional banners" ON public.promotional_banners;
CREATE POLICY "Public reads active promotional banners"
  ON public.promotional_banners FOR SELECT
  USING (is_active = true OR public.is_admin());

DROP POLICY IF EXISTS "Admins manage promotional banners" ON public.promotional_banners;
CREATE POLICY "Admins manage promotional banners"
  ON public.promotional_banners FOR ALL
  USING (public.is_admin())
  WITH CHECK (public.is_admin());

-- Seed initial Demo promotional banners idempotently if table is empty
INSERT INTO public.promotional_banners (
  id, eyebrow, title, description, cta_label, cta_href, image_url, image_alt, theme, sort_order, is_active, is_demo
)
SELECT
  'a1000000-0000-4000-8000-000000000001'::uuid,
  'Demo Edit · Limited Preview',
  'The Atelier Capsule',
  'Structured outerlayers, brushed cotton basics, and vegetable-tanned leather designed for humid Indian summers and crisp evenings.',
  'Explore Fashion',
  '/category/fashion',
  '/images/banners/atelier-capsule.jpg',
  'Structured cream linen and trench outerwear displayed on a sandstone plinth',
  'dark',
  1,
  true,
  true
WHERE NOT EXISTS (SELECT 1 FROM public.promotional_banners);

INSERT INTO public.promotional_banners (
  id, eyebrow, title, description, cta_label, cta_href, image_url, image_alt, theme, sort_order, is_active, is_demo
)
SELECT
  'a1000000-0000-4000-8000-000000000002'::uuid,
  'Demo Edit · Home & Sanctuary',
  'Warm Objects for Living',
  'Hand-turned travertine lighting, stoneware tableware, and calm organic cotton textiles for every room.',
  'Shop Home & Kitchen',
  '/category/home-kitchen',
  '/images/banners/sanctuary-home.jpg',
  'Travertine lamp beside linen bedding in a warm minimalist interior',
  'light',
  2,
  true,
  true
WHERE NOT EXISTS (
  SELECT 1 FROM public.promotional_banners
  WHERE id = 'a1000000-0000-4000-8000-000000000002'::uuid
);

-- ----------------------------------------------------------------------------
-- 5. Helper: Restore order stock atomically (idempotent via stock_decremented flag)
-- Used by admins when approving cancellations, returns, or refunds.
-- ----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION public.restore_order_inventory_if_needed(
  p_order_id uuid
)
RETURNS boolean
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

  IF NOT v_order.stock_decremented THEN
    RETURN false;
  END IF;

  FOR v_item IN
    SELECT variant_id, quantity
    FROM public.order_items
    WHERE order_id = p_order_id
  LOOP
    PERFORM public.restore_inventory_atomic(v_item.variant_id, v_item.quantity);
  END LOOP;

  UPDATE public.orders
  SET stock_decremented = false
  WHERE id = p_order_id;

  RETURN true;
END;
$$;

REVOKE ALL ON FUNCTION public.restore_order_inventory_if_needed(uuid) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.restore_order_inventory_if_needed(uuid) TO service_role;
