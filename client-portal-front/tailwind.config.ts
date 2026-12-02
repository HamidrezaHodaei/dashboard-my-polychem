import type { Config } from 'tailwindcss'

// Same font stack as the staff dashboard: IRANYekan, then Vazirmatn / Tahoma.
export default {
  theme: {
    extend: {
      fontFamily: {
        sans: ['IRANYekan', 'IRANYekanWeb', 'IranYekan', 'Vazirmatn', 'Tahoma', 'sans-serif'],
      },
    },
  },
} satisfies Partial<Config>
