-- ============================================================================
-- VELZORA — 0006_contact_messages.sql
-- Contact form submissions table with strict admin-only read/update RLS.
-- ============================================================================

CREATE TABLE IF NOT EXISTS public.contact_messages (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  name text NOT NULL,
  email text NOT NULL,
  phone text,
  subject text NOT NULL,
  order_number text,
  message text NOT NULL,
  status text NOT NULL DEFAULT 'new' CHECK (status IN ('new', 'in_review', 'resolved')),
  locale text NOT NULL DEFAULT 'en-IN',
  created_at timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT chk_contact_email_format CHECK (position('@' in email) > 1),
  CONSTRAINT chk_contact_message_len CHECK (char_length(message) >= 10)
);

CREATE INDEX IF NOT EXISTS idx_contact_messages_created
  ON public.contact_messages(created_at DESC);

ALTER TABLE public.contact_messages ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "Public submits contact inquiries" ON public.contact_messages;
CREATE POLICY "Public submits contact inquiries"
  ON public.contact_messages FOR INSERT
  TO anon, authenticated
  WITH CHECK (position('@' in email) > 1 AND char_length(message) >= 10);

DROP POLICY IF EXISTS "Admins manage contact inquiries" ON public.contact_messages;
CREATE POLICY "Admins manage contact inquiries"
  ON public.contact_messages FOR ALL
  USING (public.is_admin())
  WITH CHECK (public.is_admin());
