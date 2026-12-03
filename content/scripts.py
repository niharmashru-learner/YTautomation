# Hand-polished English voice scripts: (spoken, subtitle). {x} in the subtitle = highlighted word/number.
# Puzzles without an entry here get a script derived automatically from the bank (engine/v3.py: auto_script).
SCRIPTS = {
 'BC-001': {
  'hook': [("Most people instantly say forty-five.", "Most people instantly say {45}."), ("Will you?", "Will you?")],
  'q': [("You drive to a city at thirty kilometres per hour.", "You drive to a city at {30 km/h}."),
        ("And come back the same way at sixty.", "And come back the same way at {60}."),
        ("What's the average speed for the whole trip?", "What's the {average speed} for the whole trip?")],
  'prompt': [("Five seconds. Think!", "{5 seconds}. Think!")],
  'reveal': [("The answer is forty kilometres per hour!", "The answer is {40 km/h}!")],
  'e': [("Say the city is sixty kilometres away.", "Say the city is {60 km} away."),
        ("Going takes two hours. Coming back, just one.", "Going takes {2 hours}. Coming back, just {1}."),
        ("That's a hundred and twenty kilometres in three hours.", "That's {120 km} in {3 hours}."),
        ("So, forty!", "So, {40}!"),
        ("You spent more time at the slow speed, so it's not forty-five.", "You spent {more time} at the slow speed, so it's not {45}.")],
 },
 'BC-002': {
  'hook': [("The rule is hiding in plain sight.", "The rule is hiding in {plain sight}."), ("Can you see it?", "Can you see it?")],
  'q': [("What comes next in this sequence?", "What comes {next}?"),
        ("One, two, six, fifteen, thirty-one, fifty-six.", "{1, 2, 6, 15, 31, 56}")],
  'prompt': [("Five seconds. Find the rule!", "{5 seconds}. Find the rule!")],
  'reveal': [("The answer is ninety-two!", "The answer is {92}!")],
  'e': [("Look at the gaps between the numbers.", "Look at the {gaps} between the numbers."),
        ("One, four, nine, sixteen, twenty-five.", "{1, 4, 9, 16, 25}"),
        ("They're perfect squares!", "They're {perfect squares}!"),
        ("So the next gap is thirty-six, and fifty-six plus thirty-six is ninety-two.", "So the next gap is {36}, and {56 + 36 = 92}.")],
 },
 'BC-003': {
  'hook': [("A tiny drop in water. A shocking drop in weight.", "A tiny drop in water. A {shocking} drop in weight.")],
  'q': [("You have a hundred kilograms of potatoes.", "You have {100 kg} of potatoes."),
        ("They're ninety-nine percent water.", "They're {99% water}."),
        ("You dry them until they're ninety-eight percent water.", "You dry them until they're {98% water}."),
        ("How much do they weigh now?", "How much do they {weigh now}?")],
  'prompt': [("Five seconds. Think!", "{5 seconds}. Think!")],
  'reveal': [("The answer is fifty kilograms!", "The answer is {50 kg}!")],
  'e': [("The solid part is just one kilogram, and it never changes.", "The solid part is just {1 kg}, and it never changes."),
        ("At ninety-eight percent water, that one kilogram is two percent of the total.", "At {98% water}, that {1 kg} is {2%} of the total."),
        ("And one kilogram is two percent of fifty.", "And {1 kg} is {2%} of {50 kg}."),
        ("One percent less water. Half the weight!", "{1%} less water. {Half} the weight!")],
 },
}
CTA = [("What was your answer? Comment below!", "What was {your answer}? Comment below!"),
       ("And follow for more puzzles.", "And {follow} for more puzzles.")]
