/*
 * jobkit form filler (optional)
 *
 * It fills the text fields of an Ashby application form from your profile.
 * It never clicks Submit. It writes nothing to the network.
 *
 * How to use
 *   1. Open the job page in your browser and press "Apply".
 *   2. Open the developer console.
 *   3. Paste your profile, then paste this file:
 *
 *        window.jobkitProfile = { "name": "...", "email": "...", ... };
 *
 *   4. Read every answer, fix what is wrong, then submit by hand.
 *
 * Only the fields you list in the profile are filled. Empty fields stay empty,
 * so you always see what the form still wants.
 */
(async () => {
  const p = window.jobkitProfile;
  if (!p) {
    console.warn("jobkit: set window.jobkitProfile first.");
    return;
  }

  const setValue = (el, value) => {
    const proto =
      el.tagName === "TEXTAREA" ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
    Object.getOwnPropertyDescriptor(proto, "value").set.call(el, value);
    el.dispatchEvent(new Event("input", { bubbles: true }));
    el.dispatchEvent(new Event("change", { bubbles: true }));
  };

  const entries = [...document.querySelectorAll("div.ashby-application-form-field-entry")];
  const find = (re) => entries.find((entry) => re.test(entry.innerText));
  const fill = (re, value) => {
    if (!value) return "empty";
    const entry = find(re);
    if (!entry) return "not found";
    const input = entry.querySelector(
      "input:not([type=file]):not([type=radio]):not([type=checkbox]), textarea"
    );
    if (!input) return "no field";
    if (input.value) return "already filled";
    setValue(input, value);
    return "filled";
  };

  const report = {
    name: fill(/^(Full Legal Name|Legal Name|Full Name|Name)/i, p.name),
    email: fill(/Email/i, p.email),
    phone: fill(/Phone/i, p.phone),
    linkedin: fill(/LinkedI/i, p.linkedin),
    github: fill(/^GitHub/i, p.github),
    website: fill(/(Website|Portfolio|Personal site)/i, p.portfolio),
    location: fill(/(Current location|^Location|Where are you currently located)/i, p.location),
  };

  // Ashby location fields need a value from the dropdown, not typed text.
  const option = document.querySelector("[role=listbox] [role=option]");
  if (option) option.click();

  // Common questions, filled only when the profile has the answer.
  const answers = [
    [/notice period|availability to start/i, p.notice],
    [/salary|compensation|pay expectation/i, p.salary],
  ];
  for (const [re, value] of answers) {
    if (!value) continue;
    const entry = find(re);
    const input = entry?.querySelector("input:not([type=file]), textarea");
    if (input && !input.value) {
      setValue(input, value);
      report[re.source.slice(0, 12)] = "filled";
    }
  }

  console.table(report);
  console.info("jobkit: check every field and click Submit yourself.");
})();
