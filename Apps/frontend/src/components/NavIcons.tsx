// Ikon SVG inline ringan untuk navigasi dan antarmuka tanpa bergantung pada CDN font eksternal (KNF-03, KT-189, KT-190).
import type { SVGProps } from "react";

type IconProps = SVGProps<SVGSVGElement>;

function BaseIcon({ className = "h-5 w-5 shrink-0", children, ...props }: IconProps) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.75}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      className={className}
      {...props}
    >
      {children}
    </svg>
  );
}

export function IconHome(props: IconProps) {
  return (
    <BaseIcon {...props}>
      <path d="M3 10.5L12 3l9 7.5" />
      <path d="M5 9.5V20h14V9.5" />
      <path d="M9.5 20v-6h5v6" />
    </BaseIcon>
  );
}

export function IconHistory(props: IconProps) {
  return (
    <BaseIcon {...props}>
      <path d="M3 12a9 9 0 1 0 3-6.7L3 8" />
      <path d="M3 3v5h5" />
      <path d="M12 7v5l3 2" />
    </BaseIcon>
  );
}

export function IconFactCheck(props: IconProps) {
  return (
    <BaseIcon {...props}>
      <rect x="3" y="4" width="18" height="16" rx="2" />
      <path d="M7 9h4" />
      <path d="M7 14h4" />
      <path d="M13.5 11.5l1.8 1.8 3.2-3.6" />
    </BaseIcon>
  );
}

export function IconLeaderboard(props: IconProps) {
  return (
    <BaseIcon {...props}>
      <rect x="3" y="10" width="5" height="10" rx="1" />
      <rect x="9.5" y="4" width="5" height="16" rx="1" />
      <rect x="16" y="13" width="5" height="7" rx="1" />
    </BaseIcon>
  );
}

export function IconDownload(props: IconProps) {
  return (
    <BaseIcon {...props}>
      <path d="M12 3v12" />
      <path d="M7.5 10.5L12 15l4.5-4.5" />
      <path d="M4 17v2a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-2" />
    </BaseIcon>
  );
}

export function IconSparkles(props: IconProps) {
  return (
    <BaseIcon {...props}>
      <path d="M12 3l1.6 4.4L18 9l-4.4 1.6L12 15l-1.6-4.4L6 9l4.4-1.6L12 3z" />
      <path d="M19 15l.8 2.2L22 18l-2.2.8L19 21l-.8-2.2L16 18l2.2-.8L19 15z" />
    </BaseIcon>
  );
}

export function IconStorefront(props: IconProps) {
  return (
    <BaseIcon {...props}>
      <path d="M3 9l1.5-5h15L21 9" />
      <path d="M3 9v1a2 2 0 0 0 4 0V9" />
      <path d="M7 9v1a2 2 0 0 0 4 0V9" />
      <path d="M11 9v1a2 2 0 0 0 4 0V9" />
      <path d="M15 9v1a2 2 0 0 0 4 0V9" />
      <path d="M5 12v8h14v-8" />
      <path d="M9 20v-5h6v5" />
    </BaseIcon>
  );
}

export function IconUploadFile(props: IconProps) {
  return (
    <BaseIcon {...props}>
      <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
      <path d="M14 2v6h6" />
      <path d="M12 18v-6" />
      <path d="M9.5 14.5L12 12l2.5 2.5" />
    </BaseIcon>
  );
}

export function IconCompare(props: IconProps) {
  return (
    <BaseIcon {...props}>
      <rect x="3" y="4" width="8" height="16" rx="1.5" />
      <rect x="13" y="4" width="8" height="16" rx="1.5" />
      <path d="M6 9h2" />
      <path d="M16 9h2" />
      <path d="M6 13h2" />
      <path d="M16 13h2" />
    </BaseIcon>
  );
}

export function IconMenuBook(props: IconProps) {
  return (
    <BaseIcon {...props}>
      <path d="M2 5.5A2.5 2.5 0 0 1 4.5 3H11v17H4.5A2.5 2.5 0 0 0 2 22z" />
      <path d="M22 5.5A2.5 2.5 0 0 0 19.5 3H13v17h6.5A2.5 2.5 0 0 1 22 22z" />
    </BaseIcon>
  );
}

export function IconScience(props: IconProps) {
  return (
    <BaseIcon {...props}>
      <path d="M9 3h6" />
      <path d="M10 3v5.5l-5.2 9.1A2 2 0 0 0 6.5 20.5h11a2 2 0 0 0 1.7-2.9L14 8.5V3" />
      <path d="M7.5 15h9" />
    </BaseIcon>
  );
}

export function IconBarChart(props: IconProps) {
  return (
    <BaseIcon {...props}>
      <path d="M4 20h16" />
      <path d="M7 20v-7" />
      <path d="M12 20V8" />
      <path d="M17 20v-11" />
    </BaseIcon>
  );
}

export function IconVisibility(props: IconProps) {
  return (
    <BaseIcon {...props}>
      <path d="M2 12s3.5-6 10-6 10 6 10 6-3.5 6-10 6-10-6-10-6z" />
      <circle cx="12" cy="12" r="2.75" />
    </BaseIcon>
  );
}

export function IconVisibilityOff(props: IconProps) {
  return (
    <BaseIcon {...props}>
      <path d="M3 3l18 18" />
      <path d="M10.6 10.6A2.75 2.75 0 0 0 13.4 13.4" />
      <path d="M9.9 5.2A10.4 10.4 0 0 1 12 5c6.5 0 10 7 10 7a17.5 17.5 0 0 1-3.3 4.3" />
      <path d="M6.4 6.4A17.7 17.7 0 0 0 2 12s3.5 7 10 7a10.2 10.2 0 0 0 4-.8" />
    </BaseIcon>
  );
}

export function IconShield(props: IconProps) {
  return (
    <BaseIcon {...props}>
      <path d="M12 3l7 3v5c0 4.8-3 8.8-7 10-4-1.2-7-5.2-7-10V6l7-3z" />
      <path d="M9.5 12l1.8 1.8 3.5-3.6" />
    </BaseIcon>
  );
}

export function IconLogout(props: IconProps) {
  return (
    <BaseIcon {...props}>
      <path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4" />
      <path d="M16 17l5-5-5-5" />
      <path d="M21 12H9" />
    </BaseIcon>
  );
}

export function IconCloudDone(props: IconProps) {
  return (
    <BaseIcon {...props}>
      <path d="M6.5 19h11a4 4 0 0 0 .8-7.9A5.5 5.5 0 0 0 7.7 9.6 3.8 3.8 0 0 0 6.5 19z" />
      <path d="M9.5 14l1.7 1.7 3.3-3.4" />
    </BaseIcon>
  );
}

export function IconPlus(props: IconProps) {
  return (
    <BaseIcon {...props}>
      <path d="M12 5v14" />
      <path d="M5 12h14" />
    </BaseIcon>
  );
}

export function IconForRoute(to: string, className = "h-5 w-5 shrink-0") {
  if (to === "/beranda") return <IconHome className={className} />;
  if (to === "/riwayat-pengiriman") return <IconHistory className={className} />;
  if (to === "/antrean-verifikasi") return <IconFactCheck className={className} />;
  if (to === "/rekapitulasi" || to === "/rekap") return <IconBarChart className={className} />;
  if (to === "/pemeringkatan-saw") return <IconLeaderboard className={className} />;
  if (to === "/ekspor") return <IconDownload className={className} />;
  if (to === "/umkm") return <IconStorefront className={className} />;
  if (to === "/impor") return <IconUploadFile className={className} />;
  if (to === "/duplikat") return <IconCompare className={className} />;
  if (to === "/referensi/kbli") return <IconMenuBook className={className} />;
  if (to === "/benchmark") return <IconScience className={className} />;
  return <IconStorefront className={className} />;
}
