import { useState, useEffect, useCallback } from 'react';
import { Plus, Shield, Eye, UserCheck, UserX, Pencil, Users } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { useNavigate } from 'react-router-dom';
import { useApp } from '../context/AppContext';
import { useToast } from '../context/ToastContext';
import { useI18n } from '../context/I18nContext';
import CreateUserModal from '../components/modals/CreateUserModal';
import EditUserModal   from '../components/modals/EditUserModal';
import * as usersApi from '../services/users';
import PageScaffold from '../components/layout/PageScaffold';

const ROLE_STYLES = {
  admin:  { icon: Shield, badge: 'bg-purple-100 text-purple-700', label: 'Admin'  },
  viewer: { icon: Eye,    badge: 'bg-blue-100 text-blue-700',     label: 'Viewer' },
};

export default function Admin() {
  const navigate = useNavigate();
  const { user }  = useAuth();
  const toast     = useToast();
  const { t } = useI18n();
  const { createUserModalOpen, setCreateUserModalOpen } = useApp();

  const [users,       setUsers]      = useState([]);
  const [loading,     setLoading]    = useState(true);
  const [togglingId,  setTogglingId] = useState(null);
  const [editingUser, setEditingUser] = useState(null);

  useEffect(() => {
    if (!user)                  navigate('/');
    else if (user.role !== 'admin') navigate('/dashboard');
  }, [user]);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setUsers(await usersApi.list());
    } catch (err) {
      toast.error(err.message || t('admin.loadError'));
    } finally {
      setLoading(false);
    }
  }, [t]);

  useEffect(() => { load(); }, [load]);

  const toggleActive = async (u) => {
    setTogglingId(u.id);
    try {
      const updated = await usersApi.update(u.id, { is_active: !u.is_active });
      setUsers(prev => prev.map(x => x.id === u.id ? updated : x));
      toast.success(updated.is_active ? t('admin.activated', { username: u.username }) : t('admin.deactivated', { username: u.username }));
    } catch (err) {
      toast.error(err.message || t('admin.updateError'));
    } finally {
      setTogglingId(null);
    }
  };

  const onUserCreated = (newUser) => {
    setUsers(prev => [...prev, newUser]);
    toast.success(t('admin.accountCreated', { username: newUser.username }));
  };

  const onUserUpdated = (updatedUser) => {
    setUsers(prev => prev.map(u => u.id === updatedUser.id ? updatedUser : u));
  };

  const activeCount  = users.filter(u => u.is_active).length;
  const adminCount   = users.filter(u => u.role === 'admin').length;
  const viewerCount  = users.filter(u => u.role === 'viewer').length;

  return (
    <PageScaffold
      title={t('admin.title')}
      subtitle={t('admin.subtitle', { count: users.length, plural: users.length !== 1 ? 's' : '' })}
      icon={Users}
      action={(
        <button
          type="button"
          onClick={() => setCreateUserModalOpen(true)}
          className="inline-flex items-center gap-2 h-11 px-4 rounded-2xl bg-emerald-600 text-white text-sm font-semibold hover:bg-emerald-700 transition-colors shadow-sm"
        >
          <Plus size={16} className="text-white" />
          {t('admin.newUser')}
        </button>
      )}
    >

      {/* Stats */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 sm:gap-4">
        {[
          { label: t('admin.activeUsers'), value: activeCount, color: 'text-emerald-700' },
          { label: t('admin.admins'),      value: adminCount,  color: 'text-purple-700'  },
          { label: t('admin.viewers'),     value: viewerCount, color: 'text-blue-700'    },
        ].map(s => (
          <div key={s.label} className="bg-white/65 backdrop-blur-md border border-white/60 ring-1 ring-black/5 rounded-[22px] p-4 shadow-sm text-center">
            <p className={`text-2xl font-extrabold ${s.color}`}>{s.value}</p>
            <p className="text-xs text-slate-600 mt-1 font-semibold">{s.label}</p>
          </div>
        ))}
      </div>

      {/* Table */}
      <div className="overflow-x-auto border border-white/60 ring-1 ring-black/5 rounded-[22px] bg-white/65 backdrop-blur-md shadow-sm">
        <div className="px-4 sm:px-5 py-4 border-b border-white/60 min-w-[640px]">
          <h3 className="font-semibold text-slate-900 text-sm">{t('admin.userAccounts')}</h3>
        </div>
        {loading ? (
          <div className="flex items-center justify-center h-40">
            <div className="h-6 w-6 border-2 border-emerald-600 border-t-transparent rounded-full animate-spin" />
          </div>
        ) : users.length === 0 ? (
          <p className="px-5 py-8 text-sm text-slate-600 text-center">{t('admin.noUsers')}</p>
        ) : (
          <table className="w-full text-left text-sm min-w-[640px]">
            <thead className="text-slate-600 border-b border-white/60 text-[11px] font-bold uppercase tracking-wider bg-white/40">
              <tr>
                <th className="px-5 py-3">{t('admin.user')}</th>
                <th className="px-5 py-3">{t('admin.role')}</th>
                <th className="px-5 py-3">{t('admin.state')}</th>
                <th className="px-5 py-3 text-right">{t('common.actions')}</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-white/60">
              {users.map(u => {
                const roleStyle = ROLE_STYLES[u.role] || ROLE_STYLES.viewer;
                const RoleIcon  = roleStyle.icon;
                const isSelf    = u.id === user?.id;
                return (
                  <tr key={u.id} className="hover:bg-white/55 transition-colors">
                    <td className="px-4 sm:px-5 py-3.5">
                      <div className="flex items-center gap-3">
                        <div className="h-9 w-9 rounded-2xl bg-white/70 border border-white/60 ring-1 ring-black/5 flex items-center justify-center text-slate-700 text-xs font-extrabold shrink-0">
                          {u.username.split('_').map(w => w[0]?.toUpperCase()).join('').slice(0, 2)}
                        </div>
                        <div>
                          <p className="font-semibold text-slate-900">{u.username}</p>
                          <p className="text-[11px] text-slate-600">{u.email}</p>
                        </div>
                      </div>
                    </td>
                    <td className="px-4 sm:px-5 py-3.5">
                      <span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-bold ${roleStyle.badge}`}>
                        <RoleIcon size={10} />
                        {roleStyle.label}
                      </span>
                    </td>
                    <td className="px-4 sm:px-5 py-3.5">
                      <div className="flex items-center gap-1.5">
                        <span className={`h-1.5 w-1.5 rounded-full ${u.is_active ? 'bg-emerald-500' : 'bg-slate-400'}`} />
                        <span className={`text-xs font-semibold ${u.is_active ? 'text-emerald-700' : 'text-slate-600'}`}>
                          {u.is_active ? t('common.active') : t('common.inactive')}
                        </span>
                      </div>
                    </td>
                    <td className="px-4 sm:px-5 py-3.5 text-right">
                      <div className="flex items-center justify-end gap-2">
                        <button type="button"
                          onClick={() => setEditingUser(u)}
                          className="p-2 text-slate-700 hover:text-emerald-700 rounded-xl transition-colors cursor-pointer"
                          title={t('common.edit')}>
                          <Pencil size={13} />
                        </button>
                        <button type="button"
                          disabled={isSelf || togglingId === u.id}
                          onClick={() => toggleActive(u)}
                          title={isSelf ? t('admin.cannotModifySelf') : u.is_active ? t('control.deactivate') : t('control.activate')}
                          className={`p-2 rounded-xl transition-colors disabled:opacity-40 cursor-pointer ${
                            u.is_active
                              ? 'text-slate-700 hover:text-rose-700'
                              : 'text-slate-700 hover:text-emerald-700'
                          }`}
                        >
                          {togglingId === u.id
                            ? <span className="h-3 w-3 border border-current border-t-transparent rounded-full animate-spin inline-block" />
                            : u.is_active ? <UserX size={13} /> : <UserCheck size={13} />
                          }
                        </button>
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </div>

      {createUserModalOpen && (
        <div className="fixed inset-0 bg-black/40 backdrop-blur-sm flex items-center justify-center z-50 p-4">
          <CreateUserModal onCreated={onUserCreated} />
        </div>
      )}

      {editingUser && (
        <div className="fixed inset-0 bg-black/40 backdrop-blur-sm flex items-center justify-center z-50 p-4">
          <EditUserModal
            user={editingUser}
            onUpdated={onUserUpdated}
            onClose={() => setEditingUser(null)}
          />
        </div>
      )}
    </PageScaffold>
  );
}
