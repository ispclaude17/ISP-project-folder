// Only these emails can create an account or log in to the operator site.
// The list comes from VITE_STAFF_EMAILS in operator-site/.env (comma-separated), so real addresses
// are never committed. Rebuild after changing it.
const raw = (import.meta.env.VITE_STAFF_EMAILS as string | undefined) ?? ''

export const STAFF_EMAILS: string[] = raw.split(',').map((e) => e.trim().toLowerCase()).filter(Boolean)

export const isStaff = (email: string) => STAFF_EMAILS.includes(email.trim().toLowerCase())
