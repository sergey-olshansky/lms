import { describe, expect, it, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import { groupLessonImages } from '@/utils/lessonGallery'
import LessonGallery from '@/components/LessonGallery.vue'
import HomeworkWeek from '@/components/HomeworkWeek.vue'
import LessonImagePicker from '@/components/LessonImagePicker.vue'
import { flushPromises } from '@vue/test-utils'
const upload = vi.hoisted(() => vi.fn())
vi.mock('frappe-ui', () => ({
	Button: { template: '<button><slot name="icon"/><slot/></button>' },
	useFileUpload: () => ({ upload }),
	toast: { error: vi.fn() },
}))
const global = { mocks: { __: (v: string) => v } }
const image = (url: string) => ({
	type: 'upload',
	data: { file_type: 'JPG', file_url: url },
})
describe('Lesson images', () => {
	it('groups only adjacent images without changing the saved data', () => {
		const caption = { type: 'paragraph', data: { text: 'next' } }
		const blocks = [
			image('/a'),
			image('/b'),
			caption,
			image('/c'),
			image('javascript:bad'),
			image('/d'),
		]
		const original = JSON.stringify(blocks)
		const view = groupLessonImages(blocks)
		expect(view).toHaveLength(5)
		expect(view[0].data).toMatchObject({ readerImages: ['/a', '/b'] })
		expect(view[1]).toBe(caption)
		expect(view[3]).toBe(blocks[4])
		expect(JSON.stringify(blocks)).toBe(original)
	})
	it('shows every image inline and opens the selected one directly', async () => {
		const gallery = mount(LessonGallery, {
			props: { images: ['/one', '/two'] },
			global,
		})
		const inline = () =>
			gallery.findAll('button img').map((img) => img.attributes('src'))
		expect(inline()).toEqual(['/one', '/two'])
		const dialog = gallery.get('dialog')
		Object.defineProperty(dialog.element, 'showModal', { value: vi.fn() })
		await gallery.get('[aria-label="Enlarge image 2"]').trigger('click')
		expect(dialog.element.showModal).toHaveBeenCalledOnce()
		expect(dialog.get('img').attributes('src')).toBe('/two')
		await dialog.trigger('keydown', { key: 'ArrowRight' })
		expect(dialog.get('img').attributes('src')).toBe('/one')
		await dialog.trigger('keydown', { key: 'ArrowLeft' })
		expect(dialog.get('img').attributes('src')).toBe('/two')
		await dialog.trigger('close')
		expect(inline()).toEqual(['/one', '/two'])
		expect(dialog.find('img').exists()).toBe(false)
	})
	it('retains the chosen order and retries only failed private files', async () => {
		vi.spyOn(URL, 'createObjectURL')
			.mockReturnValueOnce('blob:a')
			.mockReturnValueOnce('blob:b')
		vi.spyOn(URL, 'revokeObjectURL').mockImplementation(() => {})
		const w = mount(LessonImagePicker, { props: { docname: 'L1' }, global })
		const input = w.get('input')
		Object.defineProperty(input.element, 'files', {
			value: ['a.jpg', 'b.png'].map((n) => new File(['test'], n)),
		})
		await input.trigger('change')
		await w.findAll('button')[2].trigger('click')
		upload
			.mockResolvedValueOnce({ file_url: '/b' })
			.mockRejectedValueOnce(new Error())
			.mockResolvedValueOnce({ file_url: '/a' })
		const send = () => w.findAll('button').at(-1)!.trigger('click')
		await send()
		await flushPromises()
		expect(w.emitted('insert')).toBeUndefined()
		await send()
		await flushPromises()
		expect(upload.mock.calls.map(([f]) => f.name)).toEqual([
			'b.png',
			'a.jpg',
			'a.jpg',
		])
		expect(upload.mock.calls[0][1]).toMatchObject({
			private: true,
			docname: 'L1',
			fieldname: 'content',
		})
		expect(w.emitted('insert')![0][0]).toEqual([
			{ file_url: '/b', file_type: 'PNG' },
			{ file_url: '/a', file_type: 'JPG' },
		])
		w.unmount()
		expect(URL.revokeObjectURL).toHaveBeenCalledTimes(2)
		vi.restoreAllMocks()
	})
})
describe('Weekly submissions', () => {
	it('opens the pending card, navigates weeks and distinguishes empty weeks from completion', async () => {
		const week = {
			start: '2026-12-07',
			end: '2026-12-13',
			total: 3,
			submitted: 2,
			next: { name: 'A', title: 'Quiz' },
		}
		const wrapper = mount(HomeworkWeek, { props: { week, offset: 0 }, global })
		expect(wrapper.text()).toContain('67%')
		await wrapper.get('button').trigger('click')
		expect(wrapper.emitted('update:offset')).toEqual([[-1]])
		await wrapper.findAll('button').at(-1)!.trigger('click')
		expect(wrapper.emitted('open')).toEqual([[week.next]])
		await wrapper.setProps({ week: { ...week, submitted: 3, next: null } })
		expect(wrapper.text()).toContain('100%')
		await wrapper.setProps({
			week: { ...week, total: 0, submitted: 0, next: null },
		})
		expect(wrapper.text()).toContain('No homework due this week.')
		expect(wrapper.find('[role=progressbar]').exists()).toBe(false)
	})
})
