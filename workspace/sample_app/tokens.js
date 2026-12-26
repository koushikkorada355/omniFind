export function createSessionToken(user) {
  return 'jwt.' + user.id;
}

export class SessionStore {
  save(session) {
    return session;
  }
}
