import { resolveLeafToken } from "./resolveLeafToken"

export function batchResolveLeafTokens(parts: string[]): string {
  const a = resolveLeafToken(parts[0] ?? "")
  const b = resolveLeafToken(parts[1] ?? "")
  const c = resolveLeafToken(parts[2] ?? "")
  return a + b + c
}