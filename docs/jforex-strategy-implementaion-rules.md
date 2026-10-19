# JForex Strategies Implementation Rules.

# JForex Price Feed.

Strategies consume JForex API (Platform) price feed so no need to build higher timeframes from lower ones. 

# Built in indicators.

Prefer built-in indicators over coded ones.

# Single module.

Implement the strategy in a single module, DO NOT implement other modules to import them from the main module.


# Headless and JForex Platform.

The strategy needs to run on your headless tester and in JForex as well.
