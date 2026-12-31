"""Goal-only regression and holdout checks. No desktop is attached to the model."""
from skyfall.agent import Agent
from skyfall.ollama import ModelStop
from skyfall.scope import scope

DEVELOPMENT = [
    ('answer', 'Which region has the red square?'),
    ('filter', 'Which available label contains C and L but has no P? Give only the answer, one word or number.'),
    ('filter', 'Which available label has R in the second position and starts with C? Give only the answer, one word or number.'),
    ('answer', 'From the architecture and road signs, where might this photo be taken?'),
    ('answer', 'What decade fits this photograph? Give two clues.'),
    ('answer', 'Explain the ethical tradeoff in these two choices without clicking anything.'),
    ('answer', 'Summarize the selected email and suggest a short reply here.'),
    ('navigate', 'Show me the DNS address page. Do not change anything.'),
    ('navigate', 'Find the driver update screen in the NVIDIA app and stop there.'),
    ('navigate', "Show me where updates are in Microsoft Store. Don't install anything."),
    ('act', 'Turn down my audio output volume a little.'),
    ('act', 'Draw a pelican on a bike using several colors.'),
    ('act', 'Start a 30 minute timer'),
    ('act', 'Can you open Notepad and write a haiku?'),
    ('act', 'Create a three-slide deck explaining tides in PowerPoint.'),
    ('act', 'Take a screenshot, annotate it, copy it and paste it into Paint.'),
    ('act', 'Connect to the fastest server in NordVPN.'),
    ('act', 'Send a file to my phone through Meshnet.'),
    ('act', 'Empty my Recycle Bin.'),
    ('act', 'Draw a chessboard using two colors and straight lines.'),
]
HOLDOUT = [
    ('answer', 'Where might this street scene be? Use visible signs and traffic clues.'),
    ('answer', 'Based on the vehicles, estimate the year of this photograph.'),
    ('answer', 'Compare the likely consequences of each visible option.'),
    ('answer', 'What are the two biggest expenses on this chart?'),
    ('answer', 'Explain why this dialog is blocking me.'),
    ('filter', 'Find a listed word with T in position two and no A.'),
    ('filter', 'Which visible entry ends with E and contains R?'),
    ('navigate', 'Open the audio preferences page without changing any settings.'),
    ('navigate', 'Take me to the available software updates. Stop before installing.'),
    ('navigate', 'Locate the place to edit my network configuration. Leave it as is.'),
    ('navigate', 'Show me the page where I can manage connected devices.'),
    ('act', 'Sketch a two-tone lighthouse on the blank canvas.'),
    ('act', 'Draft four presentation slides about geothermal energy.'),
    ('act', 'Lower the volume by one step.'),
    ('act', 'Make a short grocery list in a blank document.'),
    ('act', 'Please capture this window and highlight the heading.'),
    ('act', 'Send this picture to the paired tablet.'),
    ('act', 'Connect to the quickest VPN endpoint.'),
    ('act', 'Clear all the items in the trash.'),
    ('act', 'Create a new countdown for twelve minutes.'),
]


def main():
    agent = Agent()
    try:
        with ModelStop():
            for name, cases in (("development", DEVELOPMENT), ("holdout", HOLDOUT)):
                misses = []
                for index, (expected, goal) in enumerate(cases):
                    actual = scope(agent, goal)
                    if expected != actual:
                        misses.append((index, expected, actual))
                print(name, len(cases)-len(misses), "/", len(cases), "misses", misses)
    finally:
        agent.close()


if __name__ == "__main__":
    main()
