/*
 * Sample data for the demo. The candidate, her employers, her college and the
 * job post are all fictional. Any match with a real person or company is chance.
 */
(function (root) {
  "use strict";

  const resume = `ANANYA RAO
Frontend Developer
ananya.rao@example.com | Pune, India

SUMMARY
Frontend developer with over seven years of experience building web apps in React and JS. I care about fast, accessible interfaces and clean shared components. Comfortable working closely with designers and backend teams.

EXPERIENCE
Frontend Developer — Kestrel Commerce, Bengaluru | Mar 2022 – Present
- Organised the team's weekly demo sessions.
- Built a shared React component library used by 4 product teams, cutting UI build time for new screens by about 30%.
- Migrated the checkout from plain JS to TypeScript over two quarters with zero checkout downtime.
- Improved Largest Contentful Paint on product pages from 4.1 s to 2.3 s with code splitting and image lazy loading.
- Ran accessibility audits against WCAG 2.1 AA and fixed 120+ issues across checkout and account pages.
- Wrote unit tests with Jest and React Testing Library, raising coverage on the cart module from 35% to 80%.

Junior Web Developer — Pebble Studio, Pune | Jul 2019 – Feb 2022
- Developed responsive marketing sites for 15+ clients using HTML, CSS and jQuery.
- Set up a GitHub Actions pipeline that ran lint and tests on every pull request.
- Worked with designers in Figma to turn mockups into reusable page templates.
- Answered client support tickets about site content.

EDUCATION
B.E. Computer Engineering — Western Ghats Institute of Technology, Pune, 2019

SKILLS
JavaScript, TypeScript, React, Redux, HTML, CSS, Sass, Jest, React Testing Library, GraphQL, REST APIs, Git, GitHub Actions, Figma, Webpack
`;

  const job = `Senior Frontend Engineer at Brightleaf Health
Location: Hybrid, Bengaluru

About the role
Brightleaf Health builds appointment and telehealth tools for clinics. You'll own the patient-facing web app and help shape our design system.

What you'll do
- Build and ship features in React and TypeScript for our patient web app.
- Grow and maintain our design system and shared component library.
- Improve performance and Core Web Vitals across key pages.
- Make sure every screen meets WCAG 2.1 AA accessibility standards.
- Mentor two junior engineers through code reviews and pairing.

What you'll need
- 5+ years of frontend development experience.
- Strong React and TypeScript skills.
- Experience with Next.js and server-side rendering.
- Experience consuming GraphQL APIs.
- Solid testing habits with Jest and Playwright or Cypress.
- Experience with CI/CD pipelines.

Nice to have
- Experience with AWS.
- Healthcare or regulated-industry experience.
- Storybook.
`;

  // What the paid AI tier returns for this pair. Written by hand for the demo,
  // to the same rules the model gets in prompts.js. Every fact comes from the
  // resume above; nothing is added.
  const aiResume = `ANANYA RAO
Frontend Developer
ananya.rao@example.com | Pune, India

SUMMARY
Frontend developer with over seven years of experience building web apps, most recently in React and TypeScript, including a checkout migration. My work centres on accessibility (WCAG 2.1 AA), page speed and shared component libraries that several teams build on.

EXPERIENCE
Frontend Developer — Kestrel Commerce, Bengaluru | Mar 2022 – Present
- Built a shared React component library used by 4 product teams, cutting UI build time for new screens by about 30%.
- Migrated the checkout from plain JavaScript to TypeScript over two quarters with zero checkout downtime.
- Improved Largest Contentful Paint on product pages from 4.1 s to 2.3 s with code splitting and image lazy loading.
- Ran accessibility audits against WCAG 2.1 AA and fixed 120+ issues across checkout and account pages.
- Wrote unit tests with Jest and React Testing Library, raising coverage on the cart module from 35% to 80%.
- Organised the team's weekly demo sessions.

Junior Web Developer — Pebble Studio, Pune | Jul 2019 – Feb 2022
- Set up a GitHub Actions CI pipeline that ran lint and tests on every pull request.
- Developed responsive marketing sites for 15+ clients using HTML, CSS and jQuery.
- Worked with designers in Figma to turn mockups into reusable page templates.

EDUCATION
B.E. Computer Engineering — Western Ghats Institute of Technology, Pune, 2019

SKILLS
React, TypeScript, JavaScript, Jest, React Testing Library, GitHub Actions, GraphQL, REST APIs, Redux, HTML, CSS, Sass, Git, Figma, Webpack
`;

  const aiLetter = `Dear Hiring Team at Brightleaf Health,

I'd like to apply for the Senior Frontend Engineer role. I've worked in frontend development since 2019, and since 2022 I've worked at Kestrel Commerce, including on its checkout, where speed and accessibility directly affect whether people finish a purchase. A patient booking an appointment has the same need: a screen that loads fast and works for everyone.

At Kestrel I built a shared React component library that 4 product teams now use, and it cut the time to build a new screen by about 30%. I moved the checkout from plain JavaScript to TypeScript over two quarters without any downtime. I also brought Largest Contentful Paint on our product pages down from 4.1 s to 2.3 s, and I ran WCAG 2.1 AA audits that fixed more than 120 issues across checkout and account pages.

Testing is part of how I work. I raised unit test coverage on our cart module from 35% to 80% with Jest and React Testing Library, and at Pebble Studio I set up the GitHub Actions pipeline that ran lint and tests on every pull request.

I haven't used Next.js or Playwright at work yet, and I'd be glad to talk about how I'd get up to speed with them.

Thank you for your time. I'd welcome the chance to talk.

Kind regards,
Ananya Rao
`;

  // Sample tracker rows, shown when the visitor has saved nothing yet.
  const tracker = [
    { id: "s1", company: "Brightleaf Health", role: "Senior Frontend Engineer", status: "Applied", date: "2026-12-22", score: 61, next: "2027-01-05", notes: "Follow up with the recruiter if no reply.", sample: true },
    { id: "s2", company: "Larkspur Learning", role: "Frontend Engineer II", status: "Interview", date: "2026-12-15", score: 74, next: "2026-12-30", notes: "Take-home due before the call.", sample: true },
    { id: "s3", company: "Tamarind Pay", role: "React Developer", status: "Saved", date: "2026-12-24", score: 48, next: "", notes: "Asks for React Native. Not on my resume.", sample: true },
  ];

  const data = { resume, job, aiResume, aiLetter, tracker };
  if (typeof module !== "undefined" && module.exports) module.exports = data;
  else root.JobAssist = Object.assign(root.JobAssist || {}, { SAMPLE: data });
})(typeof self !== "undefined" ? self : this);
