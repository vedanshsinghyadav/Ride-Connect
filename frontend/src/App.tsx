import React, { useState } from 'react';
import { Lang, TEXT } from './i18n/translations';

type Tab = 'home' | 'search' | 'post' | 'auth' | 'safety';

interface DemoRide {
  id: string;
  ride_type: 'EXISTING_CAB' | 'PERSONAL_VEHICLE';
  provider_or_vehicle: string;
  pickup: string;
  destination: string;
  departure: string;
  available_seats: number;
  contribution: number;
  female_only: boolean;
  match_score: number;
  explanation: string;
}

// Clearly labeled SYNTHETIC DEMO DATA for UI preview when offline/local
const SYNTHETIC_RIDES: DemoRide[] = [
  {
    id: 'synth-1',
    ride_type: 'EXISTING_CAB',
    provider_or_vehicle: 'UBER (Already Booked)',
    pickup: 'UPES Bidholi Main Gate',
    destination: 'Jolly Grant Airport (DED)',
    departure: 'Today, 05:30 PM',
    available_seats: 2,
    contribution: 300,
    female_only: false,
    match_score: 94,
    explanation: 'Pickup 120m • Destination exact • Verified Student',
  },
  {
    id: 'synth-2',
    ride_type: 'PERSONAL_VEHICLE',
    provider_or_vehicle: 'Hyundai i20 (Verified)',
    pickup: 'UPES Kandoli Campus',
    destination: 'ISBT Dehradun',
    departure: 'Today, 06:15 PM',
    available_seats: 2,
    contribution: 150,
    female_only: true,
    match_score: 89,
    explanation: 'Route via Prem Nagar • Female-only safety preference',
  },
];

const App: React.FC = () => {
  const [tab, setTab] = useState<Tab>('home');
  const [theme, setTheme] = useState<'dark' | 'light'>('dark');
  const [lang, setLang] = useState<Lang>('en');
  const [rideFilter, setRideFilter] = useState<'ALL' | 'EXISTING_CAB' | 'PERSONAL_VEHICLE'>('ALL');
  const [postType, setPostType] = useState<'EXISTING_CAB' | 'PERSONAL_VEHICLE'>('EXISTING_CAB');
  const [toast, setToast] = useState<string | null>(null);
  const [sosTriggered, setSosTriggered] = useState(false);

  const t = TEXT[lang];

  const notify = (msg: string) => {
    setToast(msg);
    setTimeout(() => setToast(null), 3500);
  };

  const filteredRides = SYNTHETIC_RIDES.filter((r) => rideFilter === 'ALL' || r.ride_type === rideFilter);

  return (
    <div className="rc-shell" data-theme={theme}>
      <aside className="rc-sidebar" aria-label="Primary navigation">
        <div className="rc-brand">RideConnect</div>
        <button className={`rc-nav-btn ${tab === 'home' ? 'active' : ''}`} onClick={() => setTab('home')}>
          {t.navHome}
        </button>
        <button className={`rc-nav-btn ${tab === 'search' ? 'active' : ''}`} onClick={() => setTab('search')}>
          {t.navSearch}
        </button>
        <button className={`rc-nav-btn ${tab === 'post' ? 'active' : ''}`} onClick={() => setTab('post')}>
          {t.navPost}
        </button>
        <button className={`rc-nav-btn ${tab === 'auth' ? 'active' : ''}`} onClick={() => setTab('auth')}>
          {t.navAuth}
        </button>
        <button className={`rc-nav-btn ${tab === 'safety' ? 'active' : ''}`} onClick={() => setTab('safety')}>
          {t.navSafety}
        </button>
      </aside>

      <div className="rc-main">
        <header className="rc-topbar">
          <div>
            <strong>UPES & Dehradun</strong> · <span style={{ color: 'var(--text-secondary)', fontSize: 13 }}>{t.tagline}</span>
          </div>
          <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
            <select
              aria-label="Language"
              className="rc-select"
              style={{ width: 'auto' }}
              value={lang}
              onChange={(e) => setLang(e.target.value as Lang)}
            >
              <option value="en">EN</option>
              <option value="hi">हिंदी</option>
              <option value="hinglish">Hinglish</option>
            </select>
            <button
              className="rc-btn rc-btn-outline"
              onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')}
            >
              {theme === 'dark' ? 'Light' : 'Dark'}
            </button>
            <button className="rc-btn rc-btn-sos" onClick={() => setTab('safety')}>
              SOS
            </button>
          </div>
        </header>

        <main className="rc-content">
          {toast && (
            <div className="rc-card" role="status" style={{ borderColor: 'var(--accent-verified)' }}>
              {toast}
            </div>
          )}

          {tab === 'home' && (
            <>
              <div className="rc-card">
                <h1 style={{ marginTop: 0 }}>RideConnect — Student Ride Sharing</h1>
                <p style={{ color: 'var(--text-secondary)' }}>
                  Independent UPES student project (not officially affiliated with UPES). Discover and share existing
                  journeys with verified peers.
                </p>
                <div style={{ display: 'flex', gap: 12, flexWrap: 'wrap' }}>
                  <button className="rc-btn rc-btn-primary" onClick={() => setTab('search')}>
                    {t.navSearch}
                  </button>
                  <button className="rc-btn rc-btn-outline" onClick={() => setTab('post')}>
                    {t.navPost}
                  </button>
                </div>
              </div>

              <div className="rc-grid-2">
                <div className="rc-card">
                  <span className="rc-badge rc-badge-cab">EXISTING_CAB</span>
                  <h3>{t.modelATitle}</h3>
                  <p style={{ color: 'var(--text-secondary)' }}>{t.modelADesc}</p>
                </div>
                <div className="rc-card">
                  <span className="rc-badge rc-badge-personal">PERSONAL_VEHICLE</span>
                  <h3>{t.modelBTitle}</h3>
                  <p style={{ color: 'var(--text-secondary)' }}>{t.modelBDesc}</p>
                </div>
              </div>
            </>
          )}

          {tab === 'search' && (
            <>
              <div className="rc-card">
                <h2 style={{ marginTop: 0 }}>{t.navSearch} (Synthetic Demo Preview)</h2>
                <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                  {(['ALL', 'EXISTING_CAB', 'PERSONAL_VEHICLE'] as const).map((f) => (
                    <button
                      key={f}
                      className={`rc-btn ${rideFilter === f ? 'rc-btn-primary' : 'rc-btn-outline'}`}
                      onClick={() => setRideFilter(f)}
                    >
                      {f}
                    </button>
                  ))}
                </div>
              </div>

              {filteredRides.map((ride) => (
                <div key={ride.id} className="rc-card">
                  <div style={{ display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: 8 }}>
                    <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
                      <span
                        className={`rc-badge ${
                          ride.ride_type === 'EXISTING_CAB' ? 'rc-badge-cab' : 'rc-badge-personal'
                        }`}
                      >
                        {ride.ride_type}
                      </span>
                      <span className="rc-badge rc-badge-verified">Verified Student</span>
                      {ride.female_only && <span className="rc-badge rc-badge-personal">Female-Only</span>}
                    </div>
                    <strong>Match: {ride.match_score}%</strong>
                  </div>
                  <h3 style={{ marginBottom: 4 }}>
                    {ride.pickup} → {ride.destination}
                  </h3>
                  <p style={{ margin: '4px 0', color: 'var(--text-secondary)' }}>
                    {ride.provider_or_vehicle} · {ride.departure} · {ride.available_seats} seat(s) left ·{' '}
                    <strong>₹{ride.contribution} / seat</strong>
                  </p>
                  <p style={{ margin: '4px 0 12px', fontSize: 13, color: 'var(--text-secondary)' }}>
                    Why matched: {ride.explanation}
                  </p>
                  <button
                    className="rc-btn rc-btn-primary"
                    onClick={() => notify(`Join request queued for ${ride.pickup} -> ${ride.destination} (Demo)`)}
                  >
                    {t.requestJoin}
                  </button>
                </div>
              ))}
            </>
          )}

          {tab === 'post' && (
            <div className="rc-card">
              <h2 style={{ marginTop: 0 }}>{t.navPost}</h2>
              <div style={{ display: 'flex', gap: 8, marginBottom: 16 }}>
                <button
                  className={`rc-btn ${postType === 'EXISTING_CAB' ? 'rc-btn-primary' : 'rc-btn-outline'}`}
                  onClick={() => setPostType('EXISTING_CAB')}
                >
                  EXISTING_CAB
                </button>
                <button
                  className={`rc-btn ${postType === 'PERSONAL_VEHICLE' ? 'rc-btn-primary' : 'rc-btn-outline'}`}
                  onClick={() => setPostType('PERSONAL_VEHICLE')}
                >
                  PERSONAL_VEHICLE
                </button>
              </div>
              <p style={{ color: 'var(--text-secondary)', fontSize: 13 }}>
                {postType === 'EXISTING_CAB'
                  ? 'Note: You must already have an external cab arranged (Uber/Ola/Rapido). RideConnect does not book cabs.'
                  : 'Note: Your personal vehicle (2W/4W) must be verified before publishing.'}
              </p>
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  notify(`Draft ${postType} journey validated (connect backend on :8000 to persist)`);
                }}
                style={{ display: 'grid', gap: 12 }}
              >
                <input className="rc-input" placeholder="Pickup (e.g. UPES Bidholi Main Gate)" required />
                <input className="rc-input" placeholder="Destination (e.g. ISBT Dehradun)" required />
                {postType === 'EXISTING_CAB' ? (
                  <select className="rc-select" aria-label="External Cab Provider">
                    <option value="UBER">Uber (Already Booked)</option>
                    <option value="OLA">Ola (Already Booked)</option>
                    <option value="RAPIDO">Rapido (Already Booked)</option>
                  </select>
                ) : (
                  <input className="rc-input" placeholder="Verified Vehicle ID / Model" required />
                )}
                <div className="rc-grid-2">
                  <input className="rc-input" type="number" min={1} max={6} defaultValue={2} placeholder="Seats" />
                  <input className="rc-input" type="number" min={0} defaultValue={200} placeholder="Suggested ₹" />
                </div>
                <button className="rc-btn rc-btn-primary" type="submit">
                  {t.publishRide}
                </button>
              </form>
            </div>
          )}

          {tab === 'auth' && (
            <div className="rc-card">
              <h2 style={{ marginTop: 0 }}>{t.navAuth}</h2>
              <p style={{ color: 'var(--text-secondary)' }}>
                UPES College Email (`@stu.upes.ac.in`), Argon2id + JWT Rotation, and Private Student ID Verification.
              </p>
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  notify('Auth form ready — connect to POST /api/v1/auth/login');
                }}
                style={{ display: 'grid', gap: 12, maxWidth: 420 }}
              >
                <input className="rc-input" type="email" placeholder="name@stu.upes.ac.in" required />
                <input className="rc-input" type="password" placeholder="Password" required />
                <button className="rc-btn rc-btn-primary" type="submit">
                  Sign In
                </button>
              </form>
            </div>
          )}

          {tab === 'safety' && (
            <div className="rc-card" style={{ borderColor: 'var(--status-danger)' }}>
              <h2 style={{ marginTop: 0 }}>{t.sosTitle}</h2>
              <p style={{ color: 'var(--text-secondary)' }}>
                SOS operates independently of any AI/chatbot service. Live GPS sharing requires explicit consent and
                automatically stops when a ride completes or is cancelled.
              </p>
              <button
                className="rc-btn rc-btn-sos"
                onClick={() => {
                  setSosTriggered(true);
                  notify('SOS Alert Ready: Notifies Trusted Contacts & Admin Safety Desk');
                }}
              >
                {t.sosBtn}
              </button>
              {sosTriggered && (
                <p style={{ color: 'var(--status-danger)', fontWeight: 600, marginTop: 12 }}>
                  SOS Triggered (UI Demo) — Trusted Contacts & Admin Desk Alerted.
                </p>
              )}
            </div>
          )}
        </main>
      </div>

      <nav className="rc-bottom-nav" aria-label="Mobile navigation">
        <button className="rc-nav-btn" onClick={() => setTab('home')}>Home</button>
        <button className="rc-nav-btn" onClick={() => setTab('search')}>Search</button>
        <button className="rc-nav-btn" onClick={() => setTab('post')}>Post</button>
        <button className="rc-nav-btn" onClick={() => setTab('auth')}>ID</button>
        <button className="rc-nav-btn" onClick={() => setTab('safety')}>SOS</button>
      </nav>
    </div>
  );
};

export default App;
