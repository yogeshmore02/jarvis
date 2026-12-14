/* Tells the user's words apart from Jarvis's own voice coming back through the microphone.
   The microphone stays open while Jarvis talks, so it can be interrupted. */
const Echo = (() => {
  const STOP = new Set(["stop", "wait", "jarvis", "cancel", "enough", "quiet", "pause"]);
  const words = text => (text.toLowerCase().replace(/[’']/g, "").match(/[\p{L}\p{N}]+/gu) || []);

  /* Marks each heard word that matches a pair of neighbouring words Jarvis said. */
  function marks(heard, said) {
    const pairs = new Set(), single = new Set(said);
    for (let i = 1; i < said.length; i++) pairs.add(said[i - 1] + " " + said[i]);
    const hit = heard.map(() => false);
    if (heard.length === 1) hit[0] = single.has(heard[0]);
    for (let i = 1; i < heard.length; i++)
      if (pairs.has(heard[i - 1] + " " + heard[i])) hit[i - 1] = hit[i] = true;
    for (let i = 1; i < hit.length - 1; i++) // one mis-heard word inside a quote
      if (!hit[i] && hit[i - 1] && hit[i + 1]) hit[i] = true;
    return hit;
  }

  /* What the user said, with Jarvis's own words removed. "" means it was only an echo. */
  function clean(text, spoken) {
    const heard = words(text), said = words(spoken);
    if (!heard.length || !said.length) return text.trim();
    const hit = marks(heard, said), share = hit.filter(Boolean).length / hit.length;
    let lead = 0;
    while (lead < hit.length && hit[lead]) lead++;
    const rest = heard.slice(lead), fresh = rest.filter(w => !said.includes(w));
    if (lead >= 4 && (fresh.length >= 2 || rest.some(w => STOP.has(w) && !said.includes(w))))
      return text.trim().split(/\s+/).slice(-rest.length).join(" "); // echo first, then the user
    return share >= 0.6 ? "" : text.trim();
  }

  /* Is the user talking over Jarvis? Needs two words Jarvis did not say, or a word like "stop". */
  function interrupts(text, spoken) {
    const heard = words(text), said = new Set(words(spoken));
    const fresh = heard.filter(w => !said.has(w));
    return fresh.some(w => STOP.has(w)) || (fresh.length >= 2 && fresh.length / heard.length >= 0.4);
  }

  const isStop = text => /^(hey )?(jarvis )?(please )?(stop|cancel|quiet|be quiet|enough|thats enough|never ?mind|shut up|pause)( it| that| talking| please| jarvis)*$/
    .test(words(text).join(" "));

  return { clean, interrupts, isStop };
})();
if (typeof module !== "undefined") module.exports = Echo;
