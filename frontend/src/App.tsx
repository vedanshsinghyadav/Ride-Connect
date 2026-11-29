import React from 'react';

const App: React.FC = () => {
  return (
    <div style={{ padding: '2rem', fontFamily: 'Arial, sans-serif' }}>
      <h1>RideConnect</h1>
      <p>Student ride‑discovery platform – frontend prototype.</p>
      <p>Backend health check: <code>GET /api/v1/health</code></p>
    </div>
  );
};

export default App;
