// The Django service validates both the username and email fields after NFKC
// normalization and case folding. Keep the original field value for editing.
export function emailIdentity(value) {
  return value.trim().normalize('NFKC').toLowerCase().replaceAll('ß', 'ss').replaceAll('ς', 'σ')
}

export function validateEmail(value) {
  const email = emailIdentity(value)
  if (!email) return 'Enter your email address.'
  if ([...email].length > 150) return 'Use at most 150 characters after email normalization.'
  const [local, domain, ...extra] = email.split('@')
  const labels = domain?.split('.') ?? []
  const validDomain =
    domain === 'localhost' ||
    (labels.length >= 2 &&
      labels.at(-1).length >= 2 &&
      labels.every((label) => /^[\p{L}\p{N}](?:[\p{L}\p{N}-]{0,61}[\p{L}\p{N}])?$/u.test(label)))
  if (extra.length || !validDomain || !/^[-a-z0-9_+]+(?:\.[-a-z0-9_+]+)*$/.test(local))
    return 'Enter a valid email address.'
}

export function validateLogin({ email, password }) {
  return {
    email: validateEmail(email),
    password: !/\S/u.test(password) ? 'Enter your password.' : undefined,
  }
}
