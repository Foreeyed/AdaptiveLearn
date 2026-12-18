import { lazy, Suspense } from 'react'
import './learning.css'

const Markdown = lazy(() => import('react-markdown'))

export function StudyText({ children }: { children: string }) {
  return (
    <div className="markdown">
      <Suspense fallback={children}>
        <Markdown
          skipHtml
          disallowedElements={['img']}
          urlTransform={(url) => (/^https?:\/\//i.test(url) ? url : '')}
          components={{
            a: ({ href, children }) =>
              href ? (
                <a href={href} target="_blank" rel="noopener noreferrer">
                  {children}
                </a>
              ) : (
                <>{children}</>
              ),
          }}
        >
          {children}
        </Markdown>
      </Suspense>
    </div>
  )
}
