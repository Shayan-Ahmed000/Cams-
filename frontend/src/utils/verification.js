import toast from 'react-hot-toast'

// Shown after an account is created by staff: the new user must verify their email with a 6-digit code.
export function notifyVerification(data, email) {
  const v = data?.email_verification
  if (!v) return
  const code = v.dev_preview?.verification_code
  if (!code && v.email_delivery === 'not_configured') {
    toast(`Email sending is not set up, so no code was sent to ${email}. The Owner can mark this email as verified from the list (“Mark verified”).`, { duration: 12000, icon: '⚠️' })
    return
  }
  if (code) {
    toast(`Email not configured (SMTP). Verification code for ${email}: ${code}. Give it to the user — they enter it on the login page.`, { duration: 15000, icon: '✉️' })
  } else {
    toast.success(v.message || `Verification code sent to ${email}`, { duration: 6000 })
  }
}
