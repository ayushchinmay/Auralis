"""Train a small intent classifier on local model predictions, without desktop access."""
import json
from skyfall.agent import Agent
from skyfall.ollama import ModelStop
from skyfall.scope import scope
from skyfall.choice_policy import features

POSITIVE = """Pick an aisle on the upper deck.
Choose the first available lesson following 10 AM.
Select the widest bridge.
Make the label bold and centered.
Set the background to cream.
Use kilograms for the scale.
Please switch this view to compact.
Choose a place next to the exit.
Configure the report for quarterly totals.
Give the shape a solid fill.
Set it up for Monday evenings.
Pick whichever ticket has the shortest wait.
Go with the option that costs the least.
Choose the earliest bus after midnight.
Select a shade that goes with yellow.
Use the largest available buffer.
Select the option representing a mammal.
Choose the value closest to fifteen.
Pick the last opening before 4 PM.
Make my card rectangular and gold.
Select a round cap with a navy rim.
Choose the smallest available font on this panel.
Please select automatic spacing.
Pick the unit used to measure force.
Switch to single page view.
Choose the session at 16:30.
Select a pastry and a hot chocolate.
Set this form to a monthly schedule.
Use a dotted border in black.
Choose the highest mountain here.""".splitlines()

NEGATIVE = """Which distance is shortest?
Pick a good holiday for me to consider, just tell me.
Explain which resolution I should select.
Do not pick an answer.
Suggest a color for a flyer.
Locate the language screen, then stop.
I want advice on which lens to use.
Tell me the earliest available sailing.
Compare these choices.
Which option would you recommend?
Explain the difference in cost without acting.
List the three shortest routes in chat.
Where is the alignment menu?
Only tell me what you'd choose.
Do not apply any changes to the chart.
I prefer the narrow one but leave it alone.
Show where I could switch the view.
Open the photo editor.
Send a note to a colleague.
Draw a square on a canvas.
Write a recipe in a new document.
Close the current application.
Read the clock aloud.
Download a new driver.
What would happen if I selected bronze?
Select nothing until I confirm.
Do not change the language, explain it.
Find the display panel and stop there.
Identify the best answer verbally.
Should I use the normal speed?
Recommend the most efficient battery profile.
Tell me which seat is open.
Give the answer in one word.
How can I set this up myself?
Show me how to choose a date.
Don't click, just answer.
Describe the shape on the left.
Start the music player.
I need the help screen.
Leave all selections unchanged.""".splitlines()


def main():
    from sklearn.linear_model import LogisticRegression
    agent = Agent()
    rows, labels = [], []
    try:
        with ModelStop():
            for label, corpus in enumerate((NEGATIVE, POSITIVE)):
                for goal in corpus:
                    rows.append(features(agent, goal, scope(agent, goal)))
                    labels.append(label)
                    if len(labels) % 10 == 0:
                        print('Collected', len(labels), flush=True)
    finally:
        agent.close()
    from sklearn.model_selection import cross_val_predict, StratifiedKFold
    model = LogisticRegression(C=2, random_state=0)
    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=13)
    guesses = cross_val_predict(model, rows, labels, cv=cv)
    print('Out of fold accuracy', (guesses == labels).mean())
    model.fit(rows, labels)
    print('Training accuracy', model.score(rows, labels))
    print('Parameters', json.dumps([round(x, 6) for x in [*model.intercept_, *model.coef_[0]]]))
    # This second classifier can only request clarification, never authorize action.
    text_rows = [row[12:] for row in rows]
    guesses = cross_val_predict(model, text_rows, labels, cv=cv)
    print('Text-only out of fold accuracy', (guesses == labels).mean())
    model.fit(text_rows, labels)
    print('Text parameters', json.dumps([round(x, 6) for x in [*model.intercept_, *model.coef_[0]]]))


if __name__ == "__main__":
    main()
