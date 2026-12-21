import { call } from 'frappe-ui'

export type Mode = 'manual' | 'choice'
export type Card = { prompt: string; answers: string[]; wrong?: string[] }
export type Deck = {
	name: string
	title: string
	instruction: string
	published: number
	answer_mode?: Mode
}
export type Summary = Deck & {
	card_count: number
	editable: boolean
	has_choices: number
}
export type Exercise = Deck & {
	version: string
	cards: { prompt: string; options?: string[] }[]
	homework?: string
	results?: Feedback['result'][]
	preview?: boolean
}
export type Draft = Deck & { version: string; cards: Card[] }
export type Feedback = {
	result: 'exact' | 'typo' | 'wrong' | 'skipped'
	answers: string[]
}

const api = 'lms.lms.flashcards.'
export const catalog = () =>
	call<{ can_create: boolean; decks: Summary[] }>(api + 'catalog')
export const practice = (name: string, homework?: string, mode?: Mode) =>
	call<Exercise>(api + 'load_deck', { name, homework, mode })
export const edit = (name: string) =>
	call<Draft>(api + 'load_deck', { name, editing: 1 })
export const save = (draft: Draft) => call<string>(api + 'save_deck', draft)
export const answer = (
	{ name, version, homework, answer_mode }: Exercise,
	index: number,
	reply: string
) =>
	call<Feedback>(api + 'answer', {
		name,
		version,
		index,
		reply,
		homework,
		mode: answer_mode,
	})

export function message(error: unknown) {
	const e = error as { messages?: string[] }
	return (
		e?.messages?.[0] || 'Не удалось связаться с сервером. Попробуйте ещё раз.'
	)
}
