export type MlError = { error: string; message: string }

export class MlRequestError extends Error {
  code: string

  constructor(message: string, code: string) {
    super(message)
    this.code = code
  }
}

export async function callMl<T>(action: 'materials' | 'cost' | 'contractors' | 'add_contractor' | 'my_contractors' | 'remove_contractor', body: unknown): Promise<T> {
  let res: Response
  try {
    res = await fetch(`/api/ml.php?action=${action}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    })
  } catch {
    throw new MlRequestError('Could not reach the server', 'network')
  }
  let data: unknown = null
  try {
    data = await res.json()
  } catch {
    data = null
  }
  if (!res.ok) {
    const e = data as Partial<MlError> | null
    throw new MlRequestError(e?.message || `Request failed (${res.status})`, e?.error || 'http')
  }
  return data as T
}