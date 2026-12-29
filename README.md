# CompetitiveFriends

A Telegram bot that posts a weekly **current form** leaderboard for your group, using Hevy data. The winner isn't whoever lifts the most, but whoever improves the most on their own numbers and sticks to their goal.

Independent project. Not operated or endorsed by Hevy.

## Commands

| Private chat | Group |
|---|---|
| `/connect` link your Hevy account | `/join` take part in the leaderboard |
| `/myform` your score, exercise by exercise | `/leave` stop sharing |
| `/goal 3` training days per week (2 to 6) | `/leaderboard` show it now |
| `/disconnect` delete your data | `/demo` example with made-up people |

People who connect their account do not need Hevy Pro.

## How the score works

| Part | Weight | Calculation |
|---|---|---|
| Strength | 60% | Average estimated 1RM (Epley) over the last 30 days against the 60 days before, per exercise, then the median. +5% or more is full marks, 0% is half |
| Consistency | 40% | Training days against your own goal |

- Normal and failure sets of 1 to 12 reps count, in weight and reps exercises. Warm-ups, drop sets, assisted and bodyweight exercises do not.
- Every machine and cable stack labels weight differently, so a change of more than 10% on one is treated as different equipment and left out, whether it goes up or down.
- You need 2 exercises with 2 sessions in each period.

Limits: beginners improve faster than experienced lifters, a deload week lowers the score, and the estimated 1RM runs low when a set is far from failure. The settings are at the top of `competitivefriends/puntuacion.py`.

## Privacy

The bot only asks for `read-workout` and `read-exercise`. Workouts are never stored, and access tokens are encrypted. Nothing is shared in a group until each person agrees there, and weights and exercises are never shared.

The Hevy API Developer Terms (section 5) require Hevy's approval for leaderboards, so group sharing is off by default. `RANKING_APROBADO=yes` turns it on once approved.

## Run it

On Windows, with Python 3.11 or later, open `start.bat`. Elsewhere:

```
pip install -r requirements.txt
python main.py demo
```

To run the bot:

1. Create a bot with **@BotFather** in Telegram and copy its token.
2. Create an app at https://developers.hevy.com/apps with the scopes `read-workout` and `read-exercise`. The redirect URI is your public URL plus `/oauth/callback`.
3. Run `python main.py setup` and then `python main.py bot`.

`http://localhost:8000` only works for connecting from the same PC. For anyone else, host it behind HTTPS and set these environment variables: `TELEGRAM_TOKEN`, `HEVY_CLIENT_ID`, `HEVY_CLIENT_SECRET`, `PUBLIC_URL`, `CONTACTO` (contact email), `CLAVE_CIFRADO` (a Fernet key), `HOST=0.0.0.0` and `CF_DATA` (a persistent folder for the database).

Keys and data live in `%LOCALAPPDATA%`, outside this folder. Never commit `config.env`.

## Tests

`python -m unittest discover tests`
