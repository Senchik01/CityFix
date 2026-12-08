import {useState} from 'react';
import {ArrowRight, X} from 'lucide-react';
import useModalAccessibility from '../hooks/useModalAccessibility.js';

export default function LoginDialog({error, onClose, onLogin}) {
  const [password, setPassword] = useState('');
  const {dialogRef, closeRef} = useModalAccessibility(onClose);

  const submit = event => {
    event.preventDefault();
    onLogin(password);
  };

  return (
    <div className="overlay" onMouseDown={event => event.target === event.currentTarget && onClose()}>
      <section ref={dialogRef} className="modal" role="dialog" aria-modal="true" aria-labelledby="admin-login-heading">
        <button ref={closeRef} type="button" className="close" onClick={onClose} aria-label="Close admin login"><X/></button>
        <div className="eyebrow">ADMIN MODE</div><h2 id="admin-login-heading">Admin login</h2>
        <p className="muted">Admin access is for this local classroom demo only.</p>
        {error && <p className="error" role="alert">{error}</p>}
        <form onSubmit={submit}>
          <label className="field" htmlFor="admin-password"><b>Password</b>
            <input id="admin-password" type="password" required value={password}
              onChange={event => setPassword(event.target.value)}/>
          </label>
          <button type="submit" className="primary submit">Log in <ArrowRight size={17} aria-hidden="true"/></button>
        </form>
      </section>
    </div>
  );
}