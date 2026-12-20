/** Whether an avatar value is the built-in JHOW look (old default). */
export function isJhowAvatar(value: string | null | undefined): boolean {
  return value === "pet:orange-cat";
}
