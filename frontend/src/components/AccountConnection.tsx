import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import { nameOf, useCatalog } from "../catalog";
import type { Channel, LoginState, RemoteAccount } from "../types";
import { Button, ConfirmButton, ErrorNotice, Hint } from "./ui";

const CHECK_EVERY = 3000;
/** Czego serwis wymaga od konta, żeby dało się na nie publikować z zewnątrz. */
const NEEDS: Record<string, string> = {
  instagram: "Potrzebne jest konto profesjonalne (firmowe albo twórcy). Przełączysz je za darmo w ustawieniach Instagrama.",
  facebook: "Publikujemy na stronę, a nie na profil prywatny. Zaloguj się jako jej administrator.",
  linkedin: "Możesz wybrać swój profil albo stronę firmy, którą administrujesz.",
};

type Props = { brandId: string; channel: Channel; canPublish: boolean; onChanged: () => Promise<void> };

/** Łączenie konta do publikacji: logowanie na stronie serwisu w nowej karcie, tutaj czekamy na wynik. */
export function AccountConnection({ brandId, channel, canPublish, onChanged }: Props) {
  const { platforms } = useCatalog();
  const [login, setLogin] = useState("");
  const [options, setOptions] = useState<LoginState["options"]>([]);
  const [known, setKnown] = useState<RemoteAccount[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const changed = useRef(onChanged);
  changed.current = onChanged;
  const service = nameOf(platforms, channel.platform);

  useEffect(() => {
    if (!canPublish || channel.zernio_id) return;
    api.remoteAccounts(brandId, channel.id).then(setKnown).catch((e: Error) => setError(e.message));
  }, [brandId, channel.id, channel.zernio_id, canPublish]);

  useEffect(() => {
    if (!login || options.length > 0) return;
    const timer = setInterval(() => {
      api.loginState(brandId, channel.id, login).then(settle).catch((e: Error) => { setLogin(""); setError(e.message); });
    }, CHECK_EVERY);
    return () => clearInterval(timer);
  }, [brandId, channel.id, login, options.length]);

  function settle(state: LoginState) {
    setOptions(state.status === "awaiting_selection" ? state.options : []);
    if (state.status === "connected") {
      setLogin("");
      void changed.current();
    } else if (state.status === "failed" || state.status === "expired") {
      setLogin("");
      setError(state.error || "Logowanie nie zostało dokończone. Spróbuj ponownie.");
    }
  }

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setError("");
    try {
      await action();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  function start() {
    const tab = window.open("", "_blank"); // karta musi powstać od razu po kliknięciu, inaczej przeglądarka ją zablokuje
    void run(async () => {
      try {
        const started = await api.startLogin(brandId, channel.id);
        if (!tab) throw new Error("Przeglądarka zablokowała nową kartę. Zezwól Studiu na otwieranie kart i spróbuj ponownie.");
        tab.opener = null;
        tab.location.href = started.url;
        setLogin(started.id);
      } catch (e) {
        tab?.close();
        throw e;
      }
    });
  }

  return (
    <section className="card connection">
      <div className="title-row">
        <h3>Publikacja</h3>
        <Hint><p>Logujesz się na stronie serwisu, a Studio nie widzi hasła. Połączenie i dostęp do konta przechowuje Zernio.
          Bez Twojego kliknięcia w High Tide nic się nie publikuje.</p></Hint>
      </div>
      {error && <ErrorNotice message={error} />}
      {channel.zernio_id ? (
        <div className="row">
          <span>✓ Połączone jako <strong>{channel.zernio_name}</strong></span>
          {canPublish && (
            <ConfirmButton label="Odłącz" question="Odłączyć konto od publikacji?" confirm="Tak, odłącz" disabled={busy}
              onConfirm={() => run(async () => { await api.disconnectAccount(brandId, channel.id); await onChanged(); })} />
          )}
        </div>
      ) : !canPublish ? (
        <p className="muted">Żeby publikować prosto ze Studia, najpierw podłącz Zernio w <Link to="../ustawienia">Integracjach</Link>.</p>
      ) : options.length > 0 ? (
        <>
          <p>Wybierz, gdzie publikujemy:</p>
          <div className="row">
            {options.map((option) => (
              <Button key={option.id} variant="secondary" disabled={busy}
                onClick={() => run(async () => settle(await api.chooseLoginOption(brandId, channel.id, login, option.id)))}>
                {option.name}
              </Button>
            ))}
          </div>
        </>
      ) : login ? (
        <div className="row" aria-live="polite">
          <span>Dokończ logowanie w nowej karcie. Czekam na potwierdzenie z serwisu {service}…</span>
          <Button variant="quiet" onClick={() => setLogin("")}>Przerwij</Button>
        </div>
      ) : (
        <>
          <p className="muted small">{NEEDS[channel.platform] ?? `Zaloguj się na konto, na które publikujesz w serwisie ${service}.`}
            {" "}Zernio liczy za połączone konto: dwa pierwsze są bezpłatne, kolejne kosztują do 6 USD miesięcznie.</p>
          <div className="row">
            <Button disabled={busy} onClick={start}>Połącz konto</Button>
            {known.map((account) => (
              <Button key={account.id} variant="secondary" disabled={busy}
                onClick={() => run(async () => { await api.linkAccount(brandId, channel.id, account.id); await onChanged(); })}>
                Użyj połączonego: {account.name}
              </Button>
            ))}
          </div>
        </>
      )}
    </section>
  );
}
