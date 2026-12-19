import type { Change, Field, Options, Values } from './api'

const NONE = '없음'
const NO_COMPLAINT = '불만없음'
const NOT_FOOD = ['비식품', '판단불가']

export const FIELDS: Field[] = ['is_food', 'category', 'has_complaint', 'main', 'sub', 'action', 'gave_up']

/** 앞 칸을 바꾸면 뒤 칸도 분류 기준에 맞춘다. 사람이 골라야 하는 칸은 ''로 비워 둔다. */
export function settle(v: Values): Values {
  const food = v.is_food === 'Y'
  const category = NOT_FOOD.includes(v.category) === food ? '' : v.category
  if (!food || v.has_complaint === 'N')
    return { ...v, category, main: food ? NO_COMPLAINT : NONE, sub: NONE, action: null, gave_up: null }
  const main = [NONE, NO_COMPLAINT].includes(v.main) ? '' : v.main
  return { ...v, category, main, sub: v.sub === main ? NONE : v.sub }
}

/** 지금 고른 다른 칸에 맞는 선택지만 남긴다. */
export function choices(field: Field, v: Values, all: Pick<Options, 'category' | 'main' | 'action'>): string[] {
  const types = all.main.filter((t) => t !== NONE && t !== NO_COMPLAINT)
  const complaint = v.is_food === 'Y' && v.has_complaint === 'Y'
  switch (field) {
    case 'category':
      return all.category.filter((c) => NOT_FOOD.includes(c) === (v.is_food === 'N'))
    case 'main':
      return complaint ? types : [v.main]
    case 'sub':
      return complaint ? [NONE, ...types.filter((t) => t !== v.main)] : [NONE]
    case 'action':
      return complaint ? all.action : []
    case 'gave_up':
      return complaint ? ['Y', 'N'] : []
    default:
      return ['Y', 'N']
  }
}

/** 서버에 보낼 바뀐 칸. 불만이 아니게 되어 사라지는 조치는 서버가 알아서 비우므로 보내지 않는다. */
export function changes(before: Values, after: Values): Change[] {
  return FIELDS.flatMap((field) => {
    const value = after[field]
    return value === null || value === before[field] ? [] : [{ field, before: before[field], after: value }]
  })
}
