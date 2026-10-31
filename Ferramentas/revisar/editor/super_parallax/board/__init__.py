"""The casting board: vetted candidate images, the director's reactions, a digest for the agent."""

RATINGS = ("love", "like", "dislike", "veto")          # untouched (None) = usable, no opinion
SCORE = {"love": 2, "like": 1, None: 0, "dislike": -1, "veto": -2}
LEGEND = "untouched = usable, no opinion · dislike = avoid when there's a choice · veto = never use"
