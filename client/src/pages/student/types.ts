import type { EventCard } from '../../types/api'

export type Certificate = { id: string; certificateCode: string; registrationCode: string; event: EventCard; issuedAt: number | null }
