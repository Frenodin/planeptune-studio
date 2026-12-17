from planeptune import Scenario

scenario = Scenario()
first = scenario.when("loss", "heal", 25, hp=50)
scenario.when("timer", "drain", 5, after=first, seconds=2, limit=2)
scenario.when("gain", "set", 90, after=first, hp=85)
scenario.save("second-wind.svslogic.json")
