import type { Media } from '../../types/api'

export const photoAlt = (photo: Media, title: string) => photo.altText ?? photo.caption ?? `Photo from ${title}`
