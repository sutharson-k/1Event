import { getCatalystToken, usingMocks } from '../../../auth/catalyst'
import { ApiError, api, mediaUrl } from '../../../services/api'
import type { StaffMedia } from '../../../types/api'

export const IMAGE_TYPES = 'image/jpeg,image/png,image/webp'

export function checkImage(file: File): string | null {
  if (!IMAGE_TYPES.split(',').includes(file.type)) return 'Use a JPEG, PNG or WebP image.'
  if (file.size > 10 * 1024 * 1024) return 'Use an image of 10 MB or less.'
  return null
}

/** Sends one image. Uses XMLHttpRequest because fetch does not report upload progress. */
export async function uploadImage(eventId: string, kind: 'poster' | 'gallery', file: File, onProgress: (percent: number) => void): Promise<StaffMedia> {
  const body = new FormData()
  body.set('kind', kind)
  body.set('file', file)
  const path = `/admin/events/${eventId}/media`
  if (usingMocks) return api.post<StaffMedia>(path, body)

  const token = await getCatalystToken()
  if (!token) throw new ApiError(401, 'signed_out', 'Sign in to continue.')
  return new Promise((resolve, reject) => {
    const request = new XMLHttpRequest()
    request.open('POST', mediaUrl(`/api/v1${path}`))
    request.setRequestHeader('Authorization', token)
    request.responseType = 'json'
    request.upload.onprogress = (event) => event.lengthComputable && onProgress(Math.round((event.loaded / event.total) * 100))
    request.onerror = () => reject(new ApiError(0, 'network', 'The upload was interrupted. Check your connection and try again.'))
    request.onload = () => {
      if (request.status >= 200 && request.status < 300 && request.response) return resolve(request.response as StaffMedia)
      const error = request.response?.error
      reject(new ApiError(request.status, error?.code ?? 'upload_failed', error?.message ?? `The upload failed (status ${request.status}). Try again.`, error?.fields))
    }
    request.send(body)
  })
}
