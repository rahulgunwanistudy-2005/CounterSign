export function Loading({ what }: { what: string }) {
  return (
    <p className="quiet" role="status">
      Loading {what}…
    </p>
  );
}

export function Problem({ message, retry }: { message: string; retry?: () => void }) {
  return (
    <div className="stack" role="alert">
      <p className="error">{message}</p>
      {retry ? (
        <button type="button" className="button secondary" onClick={retry}>
          Try again
        </button>
      ) : null}
    </div>
  );
}

/** Every page that shows a payment says which rail it ran on. */
export function Rail({ simulated }: { simulated: boolean }) {
  return simulated ? (
    <span className="simulated">Razorpay simulator: no real payment</span>
  ) : (
    <span className="simulated">Razorpay test mode: no real money</span>
  );
}
