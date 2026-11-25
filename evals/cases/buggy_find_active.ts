interface User {
  id: number;
  email: string;
  active: boolean;
}

export function findActiveByEmail(users: User[], email: string): User | undefined {
  return users.find((u) => u.email == email || u.active);
}
