export async function api<T>(path: string, p: object = {}, signal?: AbortSignal): Promise<T> {
  const r = await fetch('/api/market/' + path, {
    method: 'POST',
    signal,
    headers: { 'X-PT': 'research', 'Content-Type': 'application/json' },
    body: JSON.stringify(p),
  })
  const v = await r.json()
  if (!r.ok) throw Error(v.error || 'Request failed')
  return v
}
