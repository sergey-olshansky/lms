import { safeUrl } from './safeUrl'

interface Block {
	type?: string
	data?: Record<string, unknown>
}

function imageUrl(block: Block) {
	const file = block?.data
	if (
		block?.type !== 'upload' ||
		typeof file?.file_type !== 'string' ||
		!/^(png|jpe?g|webp)$/i.test(file.file_type) ||
		typeof file.file_url !== 'string'
	)
		return
	return safeUrl(file.file_url)
}

// Projection for the reader only. Every non-image, including a caption, ends a run.
// Keep individual upload blocks in storage for file permissions, export and editing.
export function groupLessonImages<T extends Block>(blocks: T[]) {
	const result: T[] = []
	for (let i = 0; i < blocks.length; i++) {
		const first = blocks[i]
		const src = imageUrl(first)
		if (!src) {
			result.push(first)
			continue
		}
		const images = [src]
		while (i + 1 < blocks.length) {
			const next = imageUrl(blocks[i + 1])
			if (!next) break
			images.push(next)
			i++
		}
		result.push({ ...first, data: { ...first.data, readerImages: images } })
	}
	return result
}
