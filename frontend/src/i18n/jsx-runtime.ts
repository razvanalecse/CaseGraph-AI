/** Shared JSX boundary localises static labels and server-supplied display text. */
import { jsx as reactJsx, jsxs as reactJsxs } from 'react/jsx-runtime'
import { localiseProps } from './translate'
export { Fragment } from 'react/jsx-runtime'
export type { JSX } from 'react/jsx-runtime'
export const jsx: typeof reactJsx = (type, props, key) => reactJsx(type, localiseProps(type, props), key)
export const jsxs: typeof reactJsxs = (type, props, key) => reactJsxs(type, localiseProps(type, props), key)
