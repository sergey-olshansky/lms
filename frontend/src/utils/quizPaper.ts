import type { QuizQuestionDetails } from '@/types'
import { sanitizeAt } from '@/directives/safeHtmlLevels'

// Only presentation data from the public question. Neither answer lengths
// nor matching labels may be inferred from hidden solutions.
export function paperPrompt(question: string) {
	const blank = { hasImage: false, text: '', cells: '', imported: false }
	if (!/<img\b/i.test(question)) return blank
	const fragment = document.createElement('template')
	fragment.innerHTML = sanitizeAt('rich', question)
	const image = fragment.content.querySelector('img')
	if (!image) return blank
	const imported = /\/chemedge-task-[\w-]+\.png/i.test(image.getAttribute('src') || '')
	const alt = (image.getAttribute('alt') || '').trim().replace(/\r/g, '')
	const text = /^(Task|Задание)\s+\d+(\s|$)/i.test(alt) && alt.length < 50 ? '' : alt
	const labels = text.match(/(?:^|\n)\s*((?:А\s+Б(?:\s+В)?(?:\s+Г)?(?:\s+Д)?|X\s+Y))\s*$/u)
	const positions = Array.from(
		text.matchAll(/(?:^|\n)\s*([АБВГДXY])\)/gu),
		(match) => match[1]
	).join('')
	const ordered = /^(АБВ?Г?Д?|XY)$/u.test(positions) ? positions : ''
	const digits = text.match(/(?:выберите|укажите)\s+(два|две|три|четыре)\s/iu)
	const size = digits
		? ({ два: 2, две: 2, три: 3, четыре: 4 } as Record<string, number>)[
				digits[1].toLowerCase()
		  ]
		: 0
	return {
		hasImage: true,
		imported,
		text,
		cells: labels
			? labels[1].replace(/\s/g, '')
			: ordered || (imported && size ? ' '.repeat(size) : ''),
	}
}

export function paperOptions(details: QuizQuestionDetails) {
	const options: { index: number; value: string; caption: string }[] = []
	for (let index = 1; index <= 10; index++) {
		const value = details[`option_${index}`]
		if (value)
			options.push({
				index,
				value,
				caption: value
					.replace(new RegExp(`^${index}[.)]\\s+`), '')
					.replace(/\s*Запишите номера выбранных ответов[.\s]*Ответ:\s*$/u, ''),
			})
	}
	return options
}

export function pickPaperOption(
	details: QuizQuestionDetails,
	answer: (string | null | undefined)[],
	option: number
) {
	const value = details[`option_${option}`]
	if (!value) return
	if (!details.multiple) return [value]
	return answer.includes(value)
		? answer.filter((a) => a !== value)
		: [...answer, value]
}

// Only fold a complete matching instruction table. Different element orders,
// images and standalone questions must keep their full prompts.
export function sharedInstruction(questions: string[]) {
	if (questions.length < 2) return ''
	const prefix = questions[0].match(
		/^\s*<table\b[^>]*>(?:(?!<table\b)[\s\S])*?<\/table>/i
	)?.[0]
	if (!prefix || !/для выполнения заданий/i.test(prefix) || /<img\b/i.test(prefix)) return ''
	return questions.every(
		(question) => question.startsWith(prefix) && question.slice(prefix.length).trim()
	) ? prefix : ''
}
