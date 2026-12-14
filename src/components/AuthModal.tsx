import { useEffect, useId, useRef, useState, type FormEvent } from 'react';
import { AlertCircle, Eye, EyeOff, Lock, LogIn, UserPlus, X } from 'lucide-react';
import type { UserProfile } from '../types/armurerie';
import { loginUser, registerUser } from '../services/api';

interface AuthModalProps {
  open: boolean;
  onClose: () => void;
  onSuccess: (user: UserProfile) => void;
}

export default function AuthModal({ open, onClose, onSuccess }: AuthModalProps) {
  const dialogRef = useRef<HTMLDialogElement | null>(null);
  const titleId = useId();
  const nomId = useId();
  const emailId = useId();
  const pwdId = useId();
  const pwdHintId = useId();

  const [mode, setMode] = useState<'login' | 'register'>('login');
  const [nom, setNom] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;

    if (open) {
      if (!dialog.open) {
        if (typeof dialog.showModal === 'function') {
          dialog.showModal();
        } else {
          dialog.setAttribute('open', '');
        }
      }
    } else if (dialog.open) {
      if (typeof dialog.close === 'function') {
        dialog.close();
      } else {
        dialog.removeAttribute('open');
      }
    }
  }, [open]);

  // Fallback light-dismiss pour les navigateurs ne supportant pas encore closedby="any"
  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog || 'closedBy' in HTMLDialogElement.prototype) return;

    let pressedOutside = false;
    const isOutside = (e: PointerEvent) => {
      const r = dialog.getBoundingClientRect();
      return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
    };
    const onDown = (e: PointerEvent) => {
      pressedOutside = e.target === dialog && isOutside(e);
    };
    const onUp = (e: PointerEvent) => {
      if (pressedOutside && e.target === dialog && isOutside(e)) {
        dialog.close();
      }
      pressedOutside = false;
    };
    dialog.addEventListener('pointerdown', onDown);
    dialog.addEventListener('pointerup', onUp);
    return () => {
      dialog.removeEventListener('pointerdown', onDown);
      dialog.removeEventListener('pointerup', onUp);
    };
  }, []);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const res =
        mode === 'login'
          ? await loginUser(email, password)
          : await registerUser(nom, email, password);
      onSuccess(res.user);
      onClose();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <dialog
      ref={dialogRef}
      aria-labelledby={titleId}
      onClose={onClose}
      className="w-full max-w-md rounded-lg border border-[#3e4c63] bg-[#12161d] p-0 text-[#f3f5f8] shadow-2xl"
      {...({ closedby: 'any' } as Record<string, string>)}
    >
      <div className="p-5 sm:p-6">
        <div className="flex items-center justify-between border-b border-[#283140] pb-3">
          <h1 id={titleId} className="flex items-center gap-2 text-base font-bold text-[#f3f5f8]">
            <Lock className="h-4 w-4 text-cyan-400" aria-hidden="true" />
            {mode === 'login' ? 'Connexion Chercheur / Admin' : 'Créer un compte Chercheur'}
          </h1>
          <button
            type="button"
            onClick={onClose}
            aria-label="Fermer la fenêtre de connexion"
            className="inline-flex min-h-[2rem] min-w-[2rem] items-center justify-center rounded-md text-[#c5cdd8] transition hover:bg-[#202734] hover:text-white"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>

        <div
          role="tablist"
          aria-label="Mode d'authentification"
          className="mt-4 grid grid-cols-2 gap-1.5 rounded-lg border border-[#283140] bg-[#0c0e12] p-1 text-xs"
        >
          <button
            type="button"
            role="tab"
            aria-selected={mode === 'login'}
            onClick={() => {
              setMode('login');
              setError(null);
            }}
            className={`min-h-[2.25rem] rounded-md py-1.5 font-semibold transition ${
              mode === 'login' ? 'bg-cyan-600 text-white' : 'text-[#c5cdd8] hover:text-white'
            }`}
          >
            Connexion
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={mode === 'register'}
            onClick={() => {
              setMode('register');
              setError(null);
            }}
            className={`min-h-[2.25rem] rounded-md py-1.5 font-semibold transition ${
              mode === 'register' ? 'bg-cyan-600 text-white' : 'text-[#c5cdd8] hover:text-white'
            }`}
          >
            Inscription
          </button>
        </div>

        <form onSubmit={handleSubmit} method="post" className="mt-4 space-y-3.5">
          {mode === 'register' && (
            <div>
              <label htmlFor={nomId} className="block text-xs font-medium text-[#f3f5f8]">
                Nom complet
              </label>
              <input
                id={nomId}
                name="name"
                type="text"
                autoComplete="name"
                required
                value={nom}
                onChange={(e) => setNom(e.target.value)}
                className="mt-1 min-h-[2.5rem] w-full rounded-lg border border-[#3e4c63] bg-[#0c0e12] px-3 py-2 text-sm text-[#f3f5f8]"
              />
            </div>
          )}

          <div>
            <label htmlFor={emailId} className="block text-xs font-medium text-[#f3f5f8]">
              Adresse e-mail
            </label>
            <input
              id={emailId}
              name="email"
              type="email"
              autoComplete="email"
              autoCorrect="off"
              autoCapitalize="none"
              spellCheck={false}
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="mt-1 min-h-[2.5rem] w-full rounded-lg border border-[#3e4c63] bg-[#0c0e12] px-3 py-2 text-sm text-[#f3f5f8]"
            />
          </div>

          <div>
            <div className="flex items-baseline justify-between gap-2">
              <label htmlFor={pwdId} className="block text-xs font-medium text-[#f3f5f8]">
                Mot de passe
              </label>
              <span id={pwdHintId} className="text-xs text-[#9aa5b5]">
                6 caractères min.
              </span>
            </div>
            <div className="relative mt-1">
              <input
                id={pwdId}
                name="password"
                type={showPassword ? 'text' : 'password'}
                autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
                aria-describedby={pwdHintId}
                required
                minLength={6}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="min-h-[2.5rem] w-full rounded-lg border border-[#3e4c63] bg-[#0c0e12] py-2 pl-3 pr-10 text-sm text-[#f3f5f8]"
              />
              <button
                type="button"
                aria-pressed={showPassword}
                aria-label={showPassword ? 'Masquer le mot de passe' : 'Afficher le mot de passe'}
                title={showPassword ? 'Masquer le mot de passe' : 'Afficher le mot de passe'}
                onClick={() => setShowPassword((v) => !v)}
                className="absolute right-1.5 top-1/2 inline-flex min-h-[2rem] min-w-[2rem] -translate-y-1/2 items-center justify-center rounded-md text-[#c5cdd8] hover:bg-[#191f29] hover:text-white"
              >
                {showPassword ? (
                  <EyeOff className="h-4 w-4" aria-hidden="true" />
                ) : (
                  <Eye className="h-4 w-4" aria-hidden="true" />
                )}
              </button>
            </div>
          </div>

          {error && (
            <div
              role="alert"
              className="flex items-start gap-2 rounded-lg border border-rose-400/50 bg-rose-500/15 px-3 py-2 text-xs text-rose-200"
            >
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-300" aria-hidden="true" />
              <span>{error}</span>
            </div>
          )}

          <button
            type="submit"
            disabled={loading}
            className="inline-flex min-h-[2.625rem] w-full items-center justify-center gap-2 rounded-lg bg-cyan-600 py-2 text-sm font-semibold text-white transition hover:bg-cyan-500 disabled:opacity-50"
          >
            {mode === 'login' ? (
              <LogIn className="h-4 w-4" aria-hidden="true" />
            ) : (
              <UserPlus className="h-4 w-4" aria-hidden="true" />
            )}
            {loading ? 'Authentification...' : mode === 'login' ? 'Se connecter' : 'Créer le compte'}
          </button>
        </form>

        <div className="mt-4 border-t border-[#283140] pt-3.5 text-xs text-[#c5cdd8]">
          <div className="font-semibold text-[#f3f5f8]">Accès de démonstration (API PostgreSQL) :</div>
          <div className="mt-2 flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => {
                setMode('login');
                setEmail('admin@armurerie-enspd.cm');
                setPassword('Admin123!');
              }}
              className="min-h-[2rem] rounded-md border border-[#3e4c63] bg-[#191f29] px-2.5 py-1 text-xs font-medium text-cyan-200 transition hover:border-cyan-400"
            >
              Préremplir Admin
            </button>
            <button
              type="button"
              onClick={() => {
                setMode('login');
                setEmail('chercheur@armurerie-enspd.cm');
                setPassword('Chercheur123!');
              }}
              className="min-h-[2rem] rounded-md border border-[#3e4c63] bg-[#191f29] px-2.5 py-1 text-xs font-medium text-amber-200 transition hover:border-amber-400"
            >
              Préremplir Chercheur
            </button>
          </div>
        </div>
      </div>
    </dialog>
  );
}
