/** Same rule as backend/app/auth/college_email.py, which makes the final decision. */
const PATTERN = /^[a-z0-9](?:[a-z0-9._+-]*[a-z0-9])?@rmkcet\.ac\.in$/

export const COLLEGE_EMAIL_MESSAGE =
  'Only college mail ID login is allowed. Please use your official @rmkcet.ac.in email address.'

export function isCollegeEmail(raw: string): boolean {
  const email = raw.trim().toLowerCase()
  return email.length <= 254 && PATTERN.test(email)
}
