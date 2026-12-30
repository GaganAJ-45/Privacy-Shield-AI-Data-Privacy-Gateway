import { isValidPhoneNumber } from 'libphonenumber-js/max'
import common from '../data/common-passwords.txt?raw'
import { emailIdentity, validateEmail } from './authValidation'

const commonPasswords = new Set(common.split(/\r?\n/).map((word) => word.trim()))

function nameError(value) {
  const name = value.trim()
  if (!name) return 'Enter a name.'
  if ([...name].length > 150) return 'Use at most 150 characters.'
}

function phoneError(value) {
  const phone = value.trim()
  if (
    phone &&
    (phone.length > 20 || !/^\+?[\d ().-]+$/.test(phone) || !isValidPhoneNumber(phone, 'IN'))
  )
    return 'Enter an Indian number or include the international + country code (up to 20 characters).'
}

// Django compares names, email and their individual words using the
// multiset overlap of SequenceMatcher.quick_ratio(), with a 0.7 cutoff.
function resemblesIdentity(password, fields) {
  const letters = Array.from(password.toLowerCase())
  const counts = new Map()
  for (const letter of letters) counts.set(letter, (counts.get(letter) ?? 0) + 1)
  return fields.some((field) => {
    const value = field.trim().toLowerCase()
    return [value, ...value.split(/[^\p{L}\p{N}_]+/u)].some((part) => {
      const seen = new Map()
      let matches = 0
      for (const letter of part) {
        const count = (seen.get(letter) ?? 0) + 1
        seen.set(letter, count)
        if (count <= counts.get(letter)) matches++
      }
      return (2 * matches) / (letters.length + [...part].length) >= 0.7
    })
  })
}

export function passwordChecks({ password, first_name, last_name, email }) {
  return [
    { label: 'At least 8 characters', met: [...password].length >= 8 },
    { label: 'Not entirely numeric', met: /\S/u.test(password) && !/^\p{Nd}+$/u.test(password) },
    { label: 'Not a common password', met: !commonPasswords.has(password.toLowerCase().trim()) },
    {
      label: 'Unlike your name or email',
      met: !resemblesIdentity(password, [first_name, last_name, emailIdentity(email)]),
    },
  ]
}

export function validateRegistration(values, checks) {
  const { first_name, last_name, email, phone_number, password, confirm_password, terms_accepted } =
    values
  return {
    first_name: nameError(first_name),
    last_name: nameError(last_name),
    email: validateEmail(email),
    phone_number: phoneError(phone_number),
    password: !/\S/u.test(password)
      ? 'Enter a password.'
      : checks.some((check) => !check.met)
        ? 'Meet all the password requirements below.'
        : undefined,
    confirm_password: !confirm_password
      ? 'Confirm your password.'
      : password !== confirm_password
        ? 'Passwords do not match.'
        : undefined,
    terms_accepted: terms_accepted !== true ? 'Accept both documents to continue.' : undefined,
  }
}
