import { memo } from 'react';

const IcamMark = memo(function IcamMark() {
  return (
    <div className="inline-flex items-center gap-2 px-4 py-1.5 rounded-2xl bg-white/65 backdrop-blur-md border border-white/60 ring-1 ring-black/5 shadow-sm">
      <span className="h-5 w-5 rounded-full bg-emerald-600/90 ring-2 ring-emerald-200/70" />
      <span className="text-base font-extrabold tracking-tight text-slate-800 italic">Serre</span>
    </div>
  );
});

export default function PageScaffold({
  title,
  subtitle,
  action,
  icon: Icon,
  children,
}) {
  return (
    <div className="space-y-6 page-enter">
      <div className="premium-glass relative overflow-hidden rounded-[34px] card-enter">
        <div
          className="absolute inset-0 opacity-70 pointer-events-none"
          style={{
            backgroundImage:
              'radial-gradient(700px 350px at 12% 0%, rgba(16,185,129,0.14), transparent 60%),' +
              'radial-gradient(700px 360px at 95% 110%, rgba(34,197,94,0.10), transparent 60%),' +
              'radial-gradient(500px 300px at 50% 50%, rgba(245,158,11,0.04), transparent 60%)',
          }}
        />

        <div className="absolute -right-12 -top-16 h-44 w-44 rounded-full bg-emerald-200/15 blur-3xl pointer-events-none" />
        <div className="absolute right-20 bottom-0 h-24 w-24 rounded-full bg-amber-200/12 blur-2xl pointer-events-none" />

        <div className="relative p-5 sm:p-6 lg:p-8 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
          <div className="flex items-center gap-3 min-w-0">
            {Icon && (
              <span className="h-[52px] w-[52px] rounded-[22px] bg-gradient-to-br from-emerald-400 to-teal-400 border border-white/60 ring-1 ring-emerald-200/50 flex items-center justify-center shrink-0 shadow-md shadow-emerald-900/8">
                <Icon className="text-white drop-shadow-sm" size={20} />
              </span>
            )}
            <div className="min-w-0">
              <h2 className="text-3xl font-black tracking-tight text-slate-950 truncate">
                <span className="bg-gradient-to-r from-emerald-600 via-teal-600 to-slate-800 bg-clip-text text-transparent">{title}</span>
              </h2>
              {subtitle && (
                <p className="text-sm text-slate-600 mt-1 truncate">{subtitle}</p>
              )}
            </div>
          </div>

          <div className="flex items-center gap-3 self-start sm:self-auto shrink-0">
            {action}
            <div className="hidden md:block">
              <IcamMark />
            </div>
          </div>
        </div>
      </div>

      {children}
    </div>
  );
}

