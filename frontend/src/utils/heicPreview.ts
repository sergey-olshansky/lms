// A thumbnail and its open lightbox can share the same conversion. Keep the
// private JPEG in memory only while at least one preview is using it.
const previews = new Map<string, { jpeg: Promise<Blob>; users: number }>()
let queue = Promise.resolve()

async function convert(url: string) {
	const response = await fetch(url, { mode: 'same-origin' })
	if (!response.ok) throw new Error('Cannot load photo')
	const { heicTo } = await import('heic-to/csp')
	return heicTo({
		blob: await response.blob(),
		type: 'image/jpeg',
		quality: 0.92,
	})
}

export function acquirePreview(url: string) {
	let preview = previews.get(url)
	if (!preview) {
		// Decode one original at a time to limit peak memory for phone photos.
		const jpeg = queue.then(() => {
			if (!preview?.users) throw new Error('Preview closed')
			return convert(url)
		})
		queue = jpeg.then(
			() => {},
			() => {},
		)
		preview = { jpeg, users: 0 }
		previews.set(url, preview)
	}
	const entry = preview
	entry.users++
	return {
		jpeg: entry.jpeg,
		release() {
			if (--entry.users === 0) previews.delete(url)
		},
	}
}
