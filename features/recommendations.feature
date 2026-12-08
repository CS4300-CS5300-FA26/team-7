@recommendations
Feature: Song and artist recommendations
  As a logged-in user
  I want songs and artists similar to the one that's playing
  So that I can discover new music without searching

  # ---- Recommended songs ----

  Scenario: Viewing recommended songs
    Given I am a logged-in user
    And the song "Shake It Off" by "Taylor Swift" is playing
    When I open the recommendations for the playing song
    Then at least 3 similar songs are shown

  Scenario: Playing a recommended song refreshes the list
    Given I am a logged-in user
    And the song "Shake It Off" by "Taylor Swift" is playing
    When I open the recommendations for the playing song
    And I select the recommended song "Style" by "Taylor Swift"
    Then "Style" by "Taylor Swift" is set to play
    And at least 3 similar songs are shown

  Scenario: No song is playing when looking for song recommendations
    Given I am a logged-in user
    When I open the recommendations with nothing playing
    Then I am told to select a song to get recommendations

  # ---- Recommended artists ----

  Scenario: Viewing recommended artists
    Given I am a logged-in user
    And the song "Shake It Off" by "Taylor Swift" is playing
    When I open the recommendations for the playing song
    Then at least 3 similar artists are shown

  Scenario: Viewing a recommended artist's page
    Given I am a logged-in user
    And the song "Shake It Off" by "Taylor Swift" is playing
    When I open the recommendations for the playing song
    And I select the recommended artist "Olivia Rodrigo"
    Then I see that artist's songs and albums

  Scenario: No song is playing when looking for artist recommendations
    Given I am a logged-in user
    When I open the recommendations with nothing playing
    Then I am told to select a song to get recommendations