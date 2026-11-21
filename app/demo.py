"""Demo dataset: three teams, users scoped to different teams, and example notes
ranging from plain text to interactive HTML/CSS/JS artifacts. Idempotent."""
from .extensions import db
from .models import Note, Team, TeamMembership
from .seed import ensure_user

DEMO_PASSWORD = "password123"

TEAMS = ("Platform", "Analytics", "Design")

# (name, email, role, teams)
PEOPLE = [
    ("Lucas", "lucas@example.com", "member", ["Platform"]),
    ("Octavio", "octavio@example.com", "member", ["Platform", "Analytics"]),
    ("Maya", "maya@example.com", "member", ["Analytics"]),
    ("Sam", "sam@example.com", "member", ["Design"]),
    ("Vera", "vera@example.com", "viewer", ["Analytics"]),
]

RUNBOOK = """<h1>On-call runbook</h1>
<p>Owner: <b>Platform team</b>. Read this before your first on-call shift.</p>
<h2>When the pager fires</h2>
<ol>
  <li>Acknowledge within <b>5 minutes</b>.</li>
  <li>Check the status dashboard and the last deploy.</li>
  <li>If the last deploy is under 1 hour old, <i>roll back first</i> and investigate after.</li>
  <li>Post in <code>#incidents</code> with what you know so far.</li>
</ol>
<h2>Escalation</h2>
<ul>
  <li>Database: Octavio</li>
  <li>Networking / DNS: Lucas</li>
</ul>
<blockquote>Rule of thumb: if you have been stuck for 20 minutes, escalate.</blockquote>"""

DEPLOY_CHECKLIST = """<style>
  body { font-family: system-ui, sans-serif; padding: 12px; }
  .bar { height: 10px; background: #e9ecef; border-radius: 5px; overflow: hidden; margin: 8px 0 14px; }
  .fill { height: 100%; width: 0; background: #198754; transition: width .2s; }
  label { display: block; padding: 4px 0; }
  label.done { color: #6c757d; text-decoration: line-through; }
</style>
<h2>Release deploy checklist</h2>
<p>Tick items as you go. <span id="count"></span></p>
<div class="bar"><div class="fill" id="fill"></div></div>
<div id="items">
  <label><input type="checkbox"> All tests green on CI</label>
  <label><input type="checkbox"> Database migrations reviewed</label>
  <label><input type="checkbox"> Feature flags set for the rollout</label>
  <label><input type="checkbox"> Announce in #releases</label>
  <label><input type="checkbox"> Deploy to staging and smoke test</label>
  <label><input type="checkbox"> Deploy to production</label>
  <label><input type="checkbox"> Watch error rates for 15 minutes</label>
</div>
<script>
  const boxes = [...document.querySelectorAll('#items input')];
  function update() {
    const done = boxes.filter(b => b.checked).length;
    boxes.forEach(b => b.parentElement.classList.toggle('done', b.checked));
    document.getElementById('fill').style.width = (100 * done / boxes.length) + '%';
    document.getElementById('count').textContent = done + ' / ' + boxes.length + ' done';
  }
  boxes.forEach(b => b.addEventListener('change', update));
  update();
</script>"""

QBR_NOTES = """<h1>Q4 metrics review: meeting notes</h1>
<p><b>Attendees:</b> Maya, Octavio, Vera</p>
<h2>Highlights</h2>
<ul>
  <li>Weekly active users up <b>12%</b> quarter over quarter.</li>
  <li>Trial-to-paid conversion flat at 4.1%.</li>
  <li>Churn improved after the onboarding email changes.</li>
</ul>
<h2>Action items</h2>
<ul>
  <li>Maya: break conversion down by acquisition channel.</li>
  <li>Octavio: fix the duplicate events in the signup funnel.</li>
</ul>"""

CONVERSION_CALC = """<style>
  body { font-family: system-ui, sans-serif; padding: 12px; }
  .row { display: flex; gap: 12px; flex-wrap: wrap; }
  label { display: flex; flex-direction: column; font-size: 14px; }
  input { width: 140px; padding: 4px; }
  .out { margin-top: 16px; font-size: 22px; }
</style>
<h2>Conversion calculator</h2>
<p>Change the numbers. Results update as you type.</p>
<div class="row">
  <label>Visitors <input id="v" type="number" value="25000"></label>
  <label>Trials <input id="t" type="number" value="1200"></label>
  <label>Paid <input id="p" type="number" value="49"></label>
  <label>Price per month ($) <input id="price" type="number" value="29"></label>
</div>
<div class="out" id="out"></div>
<script>
  const val = id => Number(document.getElementById(id).value) || 0;
  function calc() {
    const v = val('v'), t = val('t'), p = val('p'), price = val('price');
    const pct = (a, b) => b ? (100 * a / b).toFixed(2) + '%' : '-';
    document.getElementById('out').innerHTML =
      'Visitor to trial: <b>' + pct(t, v) + '</b><br>' +
      'Trial to paid: <b>' + pct(p, t) + '</b><br>' +
      'New MRR: <b>$' + (p * price).toLocaleString() + '</b>';
  }
  document.querySelectorAll('input').forEach(i => i.addEventListener('input', calc));
  calc();
</script>"""

PALETTE = """<style>
  body { font-family: system-ui, sans-serif; padding: 12px; }
  .sw { display: inline-block; width: 120px; margin: 6px; cursor: pointer; text-align: center; }
  .chip { height: 70px; border-radius: 8px; border: 1px solid #ddd; }
</style>
<h2>Brand colour palette</h2>
<p>Click a swatch to see where it is used.</p>
<div id="sw"></div>
<p id="info"><i>Nothing selected.</i></p>
<script>
  const colors = [
    ['Ink', '#1d2433', 'Body text, icons'],
    ['Ocean', '#2563eb', 'Primary buttons, links'],
    ['Mint', '#10b981', 'Success states'],
    ['Amber', '#f59e0b', 'Warnings'],
    ['Paper', '#f8fafc', 'Page background'],
  ];
  const root = document.getElementById('sw');
  for (const [name, hex, use] of colors) {
    const d = document.createElement('div');
    d.className = 'sw';
    d.innerHTML = '<div class="chip" style="background:' + hex + '"></div>' + name + '<br><code>' + hex + '</code>';
    d.onclick = () => document.getElementById('info').innerHTML = '<b>' + name + ' ' + hex + '</b>: ' + use;
    root.appendChild(d);
  }
</script>"""

CRITIQUE = """<h1>Design critique: new onboarding flow</h1>
<p>Overall the flow is much clearer than the old one. Notes from Friday's critique:</p>
<ul>
  <li>Step 2 asks for too much at once. Split company details into its own step.</li>
  <li>The progress indicator should show the step names, not just dots.</li>
  <li>Empty states need an illustration and one clear call to action.</li>
</ul>
<p>Next review: <b>Thursday</b>.</p>"""

PLAIN = """Things to try in TeamNotes:

- Switch between the Visual, HTML and Preview tabs above.
- Visual is a normal rich-text editor: select text and press Bold.
- HTML shows the source. Interactive notes keep their scripts there.
- Preview runs the note's scripts in a sandbox.

This note is plain text, which works too."""

# (team, author email, title, content)
NOTES = [
    ("Platform", "lucas@example.com", "On-call runbook", RUNBOOK),
    ("Platform", "octavio@example.com", "Release deploy checklist (interactive)", DEPLOY_CHECKLIST),
    ("Platform", "lucas@example.com", "Welcome: how to use this app", PLAIN),
    ("Analytics", "maya@example.com", "Q4 metrics review: meeting notes", QBR_NOTES),
    ("Analytics", "octavio@example.com", "Conversion calculator (interactive)", CONVERSION_CALC),
    ("Design", "sam@example.com", "Brand colour palette (interactive)", PALETTE),
    ("Design", "sam@example.com", "Design critique: onboarding flow", CRITIQUE),
]


def load_demo_data():
    teams = {}
    for name in TEAMS:
        team = db.session.scalar(db.select(Team).where(Team.name == name))
        if team is None:
            team = Team(name=name)
            db.session.add(team)
        teams[name] = team
    db.session.flush()

    users = {}
    for name, email, role, team_names in PEOPLE:
        user = ensure_user(name, email, DEMO_PASSWORD, role)
        users[email] = user
        for tn in team_names:
            if teams[tn].id not in user.team_ids:
                db.session.add(TeamMembership(user_id=user.id, team_id=teams[tn].id))
    db.session.flush()

    for team_name, author, title, content in NOTES:
        team = teams[team_name]
        exists = db.session.scalar(
            db.select(Note).where(Note.team_id == team.id, Note.title == title)
        )
        if exists is None:
            uid = users[author].id
            db.session.add(Note(team_id=team.id, title=title, content=content,
                                created_by=uid, updated_by=uid))
    db.session.flush()
