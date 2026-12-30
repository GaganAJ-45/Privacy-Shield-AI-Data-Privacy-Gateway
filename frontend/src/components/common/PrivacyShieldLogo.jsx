import { useId } from 'react'
import { motion } from 'framer-motion'
import { float, useMotionAllowed } from '../../utils/motion'

const outline =
  'M113 10 Q120 6 127 10 Q169 35 211 42 Q220 44 220 54 L218 104 Q215 183 128 229 Q120 233 112 229 Q25 183 22 104 L20 54 Q20 44 29 42 Q71 35 113 10Z'
const gradients = {
  rim: ['#fff', '#58faff', '#3c91ff', '#7755ff', '#dfaeff', '#7955ff'],
  edge: ['#2092ff', '#defeff', '#478aff', '#350dae', '#ad8aff', '#f1dcff'],
  pane: ['#15daff', '#1966d4', '#242da5', '#4837b9', '#ad6aff'],
  shine: ['#ffffffab', '#d2edff22', '#ffffff00'],
  tick: ['#a5ffff', '#ffffff', '#fafaff', '#c4bcff'],
}
export default function PrivacyShieldLogo({ size = 48, animated = false }) {
  const id = useId()
  const paint = (name) => 'url(#' + id + name + ')'
  const moving = useMotionAllowed() && animated
  return (
    <div className={animated ? 'emblem hero' : 'emblem'} style={{ width: size }} aria-hidden="true">
      {animated && (
        <div className="orbit">
          <i />
          <i />
        </div>
      )}
      <motion.svg
        viewBox="0 0 240 240"
        animate={moving ? float : { y: 0, transition: { duration: 0 } }}
        whileHover={moving ? { scale: 1.045, rotate: 2 } : undefined}
      >
        <defs>
          {Object.entries(gradients).map(([name, colors]) => (
            <linearGradient
              key={name}
              id={id + name}
              x2={name === 'shine' ? '.3' : '1'}
              y2={name === 'edge' ? '.95' : '.45'}
            >
              {colors.map((color, i) => (
                <stop key={i} offset={i / (colors.length - 1)} stopColor={color} />
              ))}
            </linearGradient>
          ))}
        </defs>
        <path d={outline} fill={paint('edge')} stroke={paint('rim')} strokeWidth="4" />
        <path
          d={outline}
          transform="translate(6 6) scale(.95)"
          fill={paint('rim')}
          stroke="#fff"
          strokeWidth="1.2"
        />
        <path
          d={outline}
          transform="translate(13 13) scale(.89)"
          fill={paint('pane')}
          stroke={paint('edge')}
          strokeWidth="5"
        />
        <path d="M120 20V218Q40 176 34 103L32 54Q78 46 120 20" fill="#6afaff" opacity=".19" />
        <path
          d="M32 54Q82 43 120 20Q157 44 208 54Q94 67 43 144Q32 122 32 54"
          fill={paint('shine')}
        />
        <path d="M120 218Q199 177 206 104L208 54Q181 168 120 218" fill="#cb94ff" opacity=".25" />
        <path
          d={outline}
          transform="translate(21.6 21.6) scale(.82)"
          fill="none"
          stroke={paint('rim')}
          strokeWidth="2"
          opacity=".95"
        />
        <path
          d="M78 116L108 146L166 88"
          stroke={paint('tick')}
          strokeWidth={animated ? 19 : 24}
          strokeLinecap="round"
          strokeLinejoin="round"
          fill="none"
          className="checkmark"
        />
      </motion.svg>
    </div>
  )
}
