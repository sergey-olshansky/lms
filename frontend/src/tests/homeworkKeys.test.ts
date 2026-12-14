import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, expect, it, vi } from 'vitest'
import HomeworkKeys from '@/components/HomeworkKeys.vue'

const { call, upload } = vi.hoisted(() => ({ call: vi.fn(), upload: vi.fn() }))
vi.mock('frappe-ui', () => ({
	call,
	Button: { template: '<button><slot /></button>' },
	FileUploadHandler: class {
		on() {}
		upload = upload
	},
	toast: { error: vi.fn() },
}))

const props = { doctype: 'LMS Homework Assignment', docname: 'HW-1' }
const guide = { name: 'guide-1', file_name: 'Критерии.pdf' }
const api = 'lms.lms.homework_keys.'
beforeEach(() => {
	vi.restoreAllMocks()
	call.mockReset().mockResolvedValue([])
	upload.mockReset()
})

it('offers a save action before attaching template answers', async () => {
	const wrapper = mount(HomeworkKeys, {
		props: { doctype: 'LMS Homework', docname: '' },
		slots: { default: 'Save draft' },
	})
	expect(wrapper.text()).toContain('Save draft')
	expect(call).not.toHaveBeenCalled()
	expect(wrapper.find('input').exists()).toBe(false)
	await wrapper.setProps({ docname: 'saved' })
	await flushPromises()
	expect(call).toHaveBeenCalledWith(api + 'list_keys', {
		doctype: 'LMS Homework',
		docname: 'saved',
	})
	expect(wrapper.find('input').exists()).toBe(true)
})

it('uses the private homework endpoint and renders each successful guide only once', async () => {
	const wrapper = mount(HomeworkKeys, {
		props,
		global: { mocks: { __: (s: string) => s } },
	})
	await flushPromises()
	expect(wrapper.get('summary').text()).toContain('Только для учителя')
	expect(wrapper.get('details').attributes('open')).toBeUndefined()
	upload.mockResolvedValue(guide)
	const input = wrapper.get('input')
	const file = new File(['answers'], guide.file_name)
	Object.defineProperty(input.element, 'files', { value: [file] })
	await input.trigger('change')
	await flushPromises()
	expect(upload).toHaveBeenCalledWith(
		file,
		expect.objectContaining({
			...props,
			private: true,
			upload_endpoint: '/api/method/' + api + 'upload',
		}),
	)
	expect(wrapper.emitted('busy')).toEqual([[true], [false]])
	expect(wrapper.emitted('changed')).toHaveLength(1)
	expect(wrapper.text().split(guide.file_name)).toHaveLength(2)
	expect(wrapper.get('a').attributes('href')).toBe(
		'/api/method/' +
			api +
			'download?' +
			new URLSearchParams({ ...props, key: guide.name }),
	)
})

it('allows cancelling removal and refreshes the verdict after a confirmed change', async () => {
	call.mockResolvedValueOnce([guide])
	const wrapper = mount(HomeworkKeys, { props })
	await flushPromises()
	const remove = wrapper.get('button[aria-label="Удалить Критерии.pdf"]')
	const confirm = vi.spyOn(window, 'confirm').mockReturnValue(false)
	await remove.trigger('click')
	expect(call).toHaveBeenCalledTimes(1)
	confirm.mockReturnValue(true)
	await remove.trigger('click')
	await flushPromises()
	expect(call).toHaveBeenCalledWith(api + 'remove', {
		...props,
		key: guide.name,
	})
	expect(wrapper.emitted('changed')).toHaveLength(1)
	expect(wrapper.find('a').exists()).toBe(false)
})
