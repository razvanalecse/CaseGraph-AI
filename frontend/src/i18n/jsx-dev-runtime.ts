import { jsxDEV as reactJsxDEV } from 'react/jsx-dev-runtime'
import { localiseProps } from './translate'
export { Fragment } from 'react/jsx-dev-runtime'
export type { JSX } from 'react/jsx-dev-runtime'
export const jsxDEV: typeof reactJsxDEV = (type, props, key, isStaticChildren, source, self) =>
  reactJsxDEV(type, localiseProps(type, props), key, isStaticChildren, source, self)
