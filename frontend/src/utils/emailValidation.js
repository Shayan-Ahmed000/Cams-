export const normalizeEmail = (v = '') => v.trim().toLowerCase()
export const getEmailError = (v, { required = false } = {}) => {
  const e = normalizeEmail(v)
  if (!e) return required ? 'Email address is required.' : ''
  if (e.length > 254 || !/^[^\s@]+@[a-z0-9](?:[a-z0-9-]*[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]*[a-z0-9])?)+$/i.test(e)) return 'Enter a valid email address.'
  if (e.split('@')[0].length > 64) return 'Email address is too long.'
  return ''
}
const typos = { 'gmakl.com':'gmail.com','gmaksl.com':'gmail.com','gmial.com':'gmail.com','gmai.com':'gmail.com','gmal.com':'gmail.com','gamil.com':'gmail.com','gmaill.com':'gmail.com','gmail.dom':'gmail.com','yaho.com':'yahoo.com','yahooo.com':'yahoo.com','yhaoo.com':'yahoo.com','yahoo.dom':'yahoo.com','hotmial.com':'hotmail.com','hotmai.com':'hotmail.com','hotnail.com':'hotmail.com','hotmail.dom':'hotmail.com','outlok.com':'outlook.com','outllook.com':'outlook.com','outlook.dom':'outlook.com' }
export const getEmailSuggestion = (v) => {
  const e = normalizeEmail(v)
  if (getEmailError(e)) return null
  const [name, domain] = e.split('@')
  return typos[domain] ? name + '@' + typos[domain] : null
}
