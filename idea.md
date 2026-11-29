== Habits tracker==

Habits tracker is an applicetion to plan and verify recurent actions in the life. 

for example user can mark days whn they drink alkohol or smoke. User can plan sommthing and the check if they follow the plan.

User can create a habit defined by:
- name
- description
- pictogram
- level (optional)

After preparing a list of habits user can put the habit to a day on calendar. If the day in future habit is a black and white. If day came user must approve the habbit entry. Until user didn't pictogram stays black and white but has colored glow. 
Habit levels are show by color of glow. user define collor og glow for each level. there may be no glow.
There must be a pictogram set includong simple geometrig figures with different colors.

we need user auth (lets google auth). prepare instruction how to create google auth to work on local host and on habits.cloudopen.space domain
lets use sqlite for now to store users data. But later we switch to remote postgress sql
lets use pythons as a back end. 

Createa Dockerfile to run the app in one docker container. Create run.sh script which will build the docker image and run the container. on stop the script container must be stopped also