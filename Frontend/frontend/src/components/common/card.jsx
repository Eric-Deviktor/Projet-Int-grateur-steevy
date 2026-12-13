const Card = ({ children, title, icon: Icon, action, className = '' }) => (
  <div
    className={[
      'premium-glass premium-card-hover rounded-[28px] p-6 overflow-hidden',
      className,
    ].join(' ')}
  >
    {(title || Icon || action) && (
      <div className="flex items-center justify-between mb-5">
        <div className="flex items-center gap-2.5 min-w-0">
          {Icon && (
            <span className="h-9 w-9 rounded-2xl bg-gradient-to-br from-emerald-100 to-white border border-white/70 ring-1 ring-emerald-400/20 flex items-center justify-center shrink-0 shadow-sm">
              <Icon className="text-emerald-700" size={16} />
            </span>
          )}
          {title && (
            <h3 className="font-extrabold text-slate-900 text-sm tracking-tight truncate">
              {title}
            </h3>
          )}
        </div>
        {action && <div className="shrink-0">{action}</div>}
      </div>
    )}
    {children}
  </div>
);

export default Card;
