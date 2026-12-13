type FileRow = { name: string; file_name?: string; file_url?: string }

export function isPhoto(file: FileRow) {
	return (
		!!file.file_url &&
		/\.(bmp|gif|heic|heif|jpe?g|png|tiff?|webp)$/i.test(file.file_name || '')
	)
}

export function solutionFiles<T extends FileRow>(
	items: { files?: T[] }[],
	extra: T[] = [],
) {
	const files = [...items.flatMap((item) => item.files || []), ...extra]
	return Array.from(new Map(files.map((file) => [file.name, file])).values())
}

type Entry = {
	name: string
	ai_decision?: string
	number?: number
	reason?: string
	files?: FileRow[]
}

/** One mark per solution, including multiple solutions on the same page. */
export function reviewsByFile(items: Entry[], checkedFiles: FileRow[] = []) {
	const indexed: Record<string, Entry[]> = Object.create(null)
	for (const item of items) {
		if (!item.ai_decision) continue
		for (const file of item.files || []) {
			const rows = (indexed[file.name] ||= [])
			if (!rows.some((row) => row.name === item.name)) rows.push(item)
		}
	}
	for (const file of checkedFiles) {
		if (!indexed[file.name]) {
			indexed[file.name] = [
				{
					name: file.name,
					files: [file],
					ai_decision: 'manual',
					reason:
						'ИИ не смог связать этот файл с заданием. Проверьте решение вручную.',
				},
			]
		}
	}
	for (const rows of Object.values(indexed))
		rows.sort((a, b) => (a.number || 0) - (b.number || 0))
	return { ...indexed }
}

export const verdicts = {
	accepted: {
		label: 'Верно',
		color: 'bg-surface-green-7 text-ink-base',
		symbol: '✓',
	},
	rejected: {
		label: 'Неверно',
		color: 'bg-surface-red-7 text-ink-base',
		symbol: '−',
	},
	manual: {
		label: 'Нужна проверка',
		color: 'bg-surface-orange-1 text-ink-orange-7',
		symbol: '?',
	},
}
