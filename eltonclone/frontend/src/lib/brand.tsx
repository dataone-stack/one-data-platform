/** ONE Group brand: orange as the main colour, shared by the antd theme, the logo and the CSS. */
export const BRAND = {
  name: 'ONE Data Platform',
  primary: '#E4572E',
  primaryDark: '#C4431D',
  primarySoft: '#FFF1EB',
  ink: '#1F2430',
  muted: '#6B7280',
  bg: '#F8F6F4',
};

export function Logo({ size = 32, light = false }: { size?: number; light?: boolean }) {
  return (
    <span style={{ display: 'inline-flex', alignItems: 'center', gap: 10 }}>
      <img src="/brand/one-mark.svg" alt="" width={size} height={size}
        style={light ? { filter: 'brightness(0) invert(1)' } : undefined} />
      <span style={{ lineHeight: 1.05 }}>
        <span style={{ display: 'block', fontWeight: 800, fontSize: size * 0.62, letterSpacing: 1,
          color: light ? '#fff' : BRAND.primary }}>ONE</span>
        <span style={{ display: 'block', fontWeight: 500, fontSize: Math.max(10, size * 0.32), letterSpacing: 0.4,
          color: light ? 'rgba(255,255,255,.85)' : BRAND.muted }}>Data Platform</span>
      </span>
    </span>
  );
}
