export const API = __ENV.API;

export function options() {
  return {
    vus: Number(__ENV.VUS),
    duration: __ENV.DURATION,
    summaryTrendStats: ["med", "p(95)", "max"],
  };
}

export function unique() {
  return `load-${__VU}-${__ITER}-${Date.now()}-${Math.random()}`;
}
