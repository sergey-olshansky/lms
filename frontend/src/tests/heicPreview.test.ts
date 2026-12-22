import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { heicTo } from 'heic-to/csp'
import HomeworkPhotos from '@/components/HomeworkPhotos.vue'
import SolutionPhoto from '@/components/SolutionPhoto.vue'
import ReviewNotes from '@/components/Assessment/ReviewNotes.vue'

vi.mock('frappe-ui', () => ({
	Button: { template: '<button><slot /></button>' },
	Dialog: { template: '<section><slot /></section>' },
}))
vi.mock('heic-to/csp', () => ({ heicTo: vi.fn() }))

const translate = window.__
const file = {
	name: 'phone',
	file_name: 'IMG_1234.HEIC',
	file_url: '/api/method/download_quiz_bundle_file?attachment=phone',
}
const jpeg = new Blob(['jpeg'], { type: 'image/jpeg' })
const create = vi.fn(() => 'blob:converted')
const revoke = vi.fn()

beforeEach(() => {
	vi.stubGlobal(
		'fetch',
		vi.fn().mockResolvedValue({
			ok: true,
			blob: async () => new Blob(['heic']),
		}),
	)
	vi.stubGlobal(
		'URL',
		class extends URL {
			static createObjectURL = create
			static revokeObjectURL = revoke
		},
	)
	vi.mocked(heicTo).mockResolvedValue(jpeg)
})
afterEach(() => {
	vi.unstubAllGlobals()
	vi.clearAllMocks()
})

it('shares a conversion between the thumbnail and lightbox and keeps the original download', async () => {
	const wrapper = mount(HomeworkPhotos, {
		global: { mocks: { __: translate } },
		props: { rows: [file], scope: 'quiz', reviews: {} },
	})
	expect(wrapper.get('img').attributes('src')).toBe(file.file_url)
	expect(fetch).not.toHaveBeenCalled()
	await wrapper.get('button').trigger('click')
	await Promise.all(wrapper.findAll('img').map((img) => img.trigger('error')))
	await vi.waitFor(() => expect(create).toHaveBeenCalledTimes(2))
	expect(fetch).toHaveBeenCalledExactlyOnceWith(file.file_url, {
		mode: 'same-origin',
	})
	expect(heicTo).toHaveBeenCalledTimes(1)
	expect(wrapper.findAll('img').map((img) => img.attributes('src'))).toEqual([
		'blob:converted',
		'blob:converted',
	])
	expect(wrapper.get('a[download]').attributes('href')).toBe(file.file_url)
	expect(wrapper.get('a[download]').attributes('download')).toBe(file.file_name)
	await wrapper.get('[data-testid="quiz-photo-close"]').trigger('click')
	expect(revoke).toHaveBeenCalledTimes(1)
	wrapper.unmount()
	expect(revoke).toHaveBeenCalledTimes(2)
})

it('also previews HEIF in the review dialog', async () => {
	const wrapper = mount(ReviewNotes, {
		props: {
			items: [
				{ name: 'question', files: [{ ...file, file_name: 'photo.heif' }] },
			],
		},
	})
	await wrapper.get('button').trigger('click')
	await wrapper.get('img').trigger('error')
	await vi.waitFor(() =>
		expect(wrapper.get('img').attributes('src')).toBe('blob:converted'),
	)
	wrapper.unmount()
})

it('shows the download fallback on a corrupt image without retrying endlessly', async () => {
	vi.mocked(heicTo).mockRejectedValueOnce(new Error('Invalid HEIC'))
	const wrapper = mount(HomeworkPhotos, {
		global: { mocks: { __: translate } },
		props: { rows: [file], scope: 'quiz' },
	})
	await wrapper.get('button').trigger('click')
	await wrapper.get('[data-testid="quiz-photo-full"]').trigger('error')
	await vi.waitFor(() =>
		expect(wrapper.text()).toContain('Preview unavailable'),
	)
	expect(wrapper.get('a').attributes('href')).toBe(file.file_url)
	expect(create).not.toHaveBeenCalled()
	wrapper.unmount()
})

it('ignores a late result after switching to a regular JPEG', async () => {
	let finish!: (blob: Blob) => void
	vi.mocked(heicTo).mockReturnValueOnce(
		new Promise((resolve) => {
			finish = resolve
		}),
	)
	const onError = vi.fn()
	const wrapper = mount(SolutionPhoto, { props: { file, onError } })
	await wrapper.get('img').trigger('error')
	await vi.waitFor(() => expect(heicTo).toHaveBeenCalledOnce())
	await wrapper.setProps({
		file: { file_name: 'other.jpg', file_url: '/other.jpg' },
	})
	finish(jpeg)
	await flushPromises()
	expect(wrapper.get('img').attributes('src')).toBe('/other.jpg')
	expect(create).not.toHaveBeenCalled()
	await wrapper.get('img').trigger('error')
	expect(onError).toHaveBeenCalledOnce()
	expect(fetch).toHaveBeenCalledOnce()
	wrapper.unmount()
})
