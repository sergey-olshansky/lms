import { flushPromises, mount } from '@vue/test-utils'
import { describe, expect, it, vi } from 'vitest'
import BankRegrade from '@/components/Assessment/BankRegrade.vue'

const call = vi.hoisted(() => vi.fn())
vi.mock('frappe-ui', () => ({ call }))
vi.mock('@/utils/resource', () => ({ resourceErrorMessage: () => 'error' }))

describe('Bank regrading', () => {
	it('only applies the reviewed change after confirmation, once', async () => {
		const preview = {
			before: 8, after: 9, version: 'v1',
			changes: [{ number: 4, row: 'row', before: 0, after: 1 }],
		}
		call.mockResolvedValueOnce(preview).mockResolvedValueOnce(preview).mockResolvedValueOnce({ score: 9 })
		const wrapper = mount(BankRegrade, { props: { submission: 'S1' } })
		await wrapper.get('button').trigger('click')
		await flushPromises()
		expect(wrapper.text()).toContain('8 → 9')
		expect(wrapper.text()).toContain('№ 4 · 0 → 1')
		await wrapper.findAll('button')[2].trigger('click')
		expect(call).toHaveBeenCalledTimes(1)
		await wrapper.get('button').trigger('click')
		await flushPromises()
		const confirm = wrapper.findAll('button')[1]
		await Promise.all([confirm.trigger('click'), confirm.trigger('click')])
		await flushPromises()
		expect(call).toHaveBeenCalledTimes(3)
		expect(call).toHaveBeenLastCalledWith('lms.lms.laboratory.regrade.apply', {
			submission: 'S1', version: 'v1',
		})
		expect(wrapper.emitted('updated')).toHaveLength(1)
	})
})
