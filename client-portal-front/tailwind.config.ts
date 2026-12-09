import type { Config } from 'tailwindcss'

// Same font stack as the staff dashboard: IRANYekan, then Vazirmatn / Tahoma.
export default {
  // `hover:` styles only apply on devices that really hover (mouse / trackpad). On touch screens they used to
  // "stick" after a tap; on desktop nothing changes.
  future: { hoverOnlyWhenSupported: true },
  theme: {
    extend: {
      fontFamily: {
        sans: ['IRANYekan', 'IRANYekanWeb', 'IranYekan', 'Vazirmatn', 'Tahoma', 'sans-serif'],
      },
    },
  },
} satisfies Partial<Config>
