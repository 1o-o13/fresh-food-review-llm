import { describe, expect, it } from 'vitest'
import type { Values } from './api'
import { changes, choices, settle } from './edit'

const base: Values = { is_food: 'Y', category: '채소', has_complaint: 'Y', main: '신선도', sub: '포장', action: '환불', gave_up: 'N' }
const all = { category: ['채소', '비식품', '판단불가'], main: ['신선도', '포장', '불만없음', '없음'], action: ['환불'] }

describe('settle', () => {
  it('기준에 맞는 값은 그대로 둔다', () => expect(settle(base)).toEqual(base))

  it('식품이 아니면 유형과 조치를 비우고 카테고리는 사람이 고르게 한다', () =>
    expect(settle({ ...base, is_food: 'N' })).toMatchObject({ category: '', main: '없음', sub: '없음', action: null, gave_up: null }))

  it('불만이 없으면 유형은 불만없음이 된다', () =>
    expect(settle({ ...base, has_complaint: 'N' })).toMatchObject({ category: '채소', main: '불만없음', sub: '없음', action: null }))

  it('새로 불만이 된 리뷰는 유형을 골라야 한다', () => expect(settle({ ...base, main: '불만없음', sub: '없음' }).main).toBe(''))

  it('주 불만과 같아진 부 불만은 없음이 된다', () => expect(settle({ ...base, main: '포장' }).sub).toBe('없음'))
})

describe('changes', () => {
  it('바뀐 칸만 보낸다', () =>
    expect(changes(base, { ...base, main: '포장', sub: '없음' })).toEqual([
      { field: 'main', before: '신선도', after: '포장' },
      { field: 'sub', before: '포장', after: '없음' },
    ]))

  it('사라진 조치는 보내지 않고, 새로 정한 조치는 null에서 바뀐 것으로 보낸다', () => {
    expect(changes(base, { ...base, action: null, gave_up: null })).toEqual([])
    expect(changes({ ...base, action: null }, base)).toEqual([{ field: 'action', before: null, after: '환불' }])
  })
})

it('선택지는 다른 칸에 맞는 것만 나온다', () => {
  expect(choices('category', base, all)).toEqual(['채소'])
  expect(choices('category', { ...base, is_food: 'N' }, all)).toEqual(['비식품', '판단불가'])
  expect(choices('sub', base, all)).toEqual(['없음', '포장'])
})
