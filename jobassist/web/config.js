/* Where the page finds the JobAssist API.
   apiBase "" (default): same origin, as when `python -m jobassist serve` or the container serves this page.
   For a static copy (GitHub Pages), set the backend's address, for example a free Render web service:
     window.JOBASSIST_CONFIG = { apiBase: "https://jobassist.onrender.com" };
   The Pages workflow writes this file from the repository variable JOBASSIST_API_BASE when it is set. */
window.JOBASSIST_CONFIG = { apiBase: "" };
