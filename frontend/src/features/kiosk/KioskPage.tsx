// Citizen kiosk. Push-to-Sign capture and decision views arrive in Roadmap Step 2.6.
export function KioskPage() {
  return (
    <main className="kiosk min-h-dvh bg-paper text-ink">
      <header className="border-b-8 border-signal px-10 py-8">
        <p className="text-kiosk-sm font-semibold uppercase tracking-widest">Elçi</p>
        <h1 className="text-kiosk-xl font-black leading-tight">İşaret Dili Masası</h1>
      </header>
      <section aria-label="Durum" className="px-10 py-12 text-kiosk-md">
        Hazırlanıyor…
      </section>
    </main>
  )
}
