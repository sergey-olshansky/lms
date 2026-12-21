import { call } from 'frappe-ui'

export type Card = { prompt: string; answers: string[] }
export type Deck = {
	name: string
	title: string
	instruction: string
	published: number
}
export type Summary = Deck & { card_count: number; editable: boolean }
export type Exercise = Deck & { version: string; cards: Pick<Card, 'prompt'>[] }
export type Draft = Deck & { version: string; cards: Card[] }
export type Feedback = {
	result: 'exact' | 'typo' | 'wrong' | 'skipped'
	answers: string[]
}

const api = 'lms.lms.flashcards.'
export const catalog = () =>
	call<{ can_create: boolean; decks: Summary[] }>(api + 'catalog')
export const practice = (name: string) =>
	call<Exercise>(api + 'load_deck', { name })
export const edit = (name: string) =>
	call<Draft>(api + 'load_deck', { name, editing: 1 })
export const save = (draft: Draft) => call<string>(api + 'save_deck', draft)
export const answer = (
	{ name, version }: Exercise,
	index: number,
	reply: string
) => call<Feedback>(api + 'answer', { name, version, index, reply })

export function message(error: unknown) {
	const e = error as { messages?: string[] }
	return (
		e?.messages?.[0] || 'Не удалось связаться с сервером. Попробуйте ещё раз.'
	)
}
