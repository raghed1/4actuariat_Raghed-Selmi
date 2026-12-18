# Microservices et migration du laboratoire

Angular conserve ses routes. Nginx les transmet au backend Organisations, qui
relaie les routes Projet et ProjetDetaille vers le service Spring Boot Projets.
Organisations possède les entreprises et les équipes. Projets possède ses
projets, leurs détails et les affectations par identifiant d’équipe. Les deux
services ont des instances MySQL et volumes distincts. Le backend Organisations
est le seul service autorisé à appeler les opérations internes Projets sur K3s.

Une affectation vérifie d’abord l’équipe, puis le service Projets valide et
enregistre le projet. Deux demandes identiques donnent une seule affectation.
Le verrou de l’équipe sérialise l’affectation avec la suppression de cette même
équipe. Si Projets est indisponible, la suppression est reportée et les appels
vers Projets répondent 503. Les pages Entreprises restent utilisables. Une
suppression qui s’interrompt entre la suppression distante des liens et la
suppression locale peut être relancée. Cette coordination reste synchrone et
n’offre pas de transaction distribuée.

## Contrôle des pannes et supervision

Le client REST Organisations utilise Resilience4j. Il observe les dix derniers
appels. Dès cinq observations, un taux d’échec d’au moins 60 % ouvre le circuit
pendant quinze secondes. Deux appels de sonde permettent ensuite de réévaluer
le service. Une réponse 404 indique un projet absent et laisse le circuit
fonctionner. Une erreur de connexion ou un circuit ouvert produit un HTTP 503.

Dans Grafana, sélectionnez Organisations ou Projets dans le tableau de bord API.
Prometheus évalue pour chacun la disponibilité, le taux de 5xx et la latence p95.
Le Control Center propose aussi la disponibilité, le débit et le p95 de Projets.
Un HTTP 200 sur Entreprises peut coexister avec un HTTP 503 sur Projets.

## Automatisation Jenkins

Le job doit lire le Jenkinsfile de la branche à tester. Le plugin GitHub
réagit aux événements livrés au point d’entrée Jenkins `/github-webhook/`.
La vérification Git planifiée prend le relais toutes les cinq minutes.
Pour utiliser le webhook, configurer côté GitHub une URL HTTPS accessible,
vérifier le secret du webhook côté Jenkins et contrôler la livraison d’un push.
Pour les e-mails, configurer le serveur SMTP de l’extension Email Extension,
enregistrer le destinataire en texte secret sous `gestion-notification-recipient`
et activer `EMAIL_NOTIFICATIONS` dans le job de confiance. Vérifier un échec
puis un retour au succès et conserver les numéros de build correspondants.

Les deux analyses SonarQube utilisent les clés `devops-gestion-projets` et
`devops-gestion-projets-service`. Le jeton doit autoriser ces deux analyses.
La publication Docker Hub sur main utilise le dépôt
`raghed1/raghedselmi_4actuariat_projetdevops` et les préfixes de tags `organisations-`,
`projects-` et `frontend-`. Le registre local du laboratoire utilise les
références historiques contrôlées par les politiques d’admission.

## Compose

Pour une base neuve, lancez la commande du guide habituel. Compose construit
également `projects` et crée le volume `projects-data`. Vous pouvez renseigner
`PROJECTS_DB_PASSWORD` et `PROJECTS_DB_ROOT_PASSWORD` dans le fichier `.env`
ignoré par Git pour utiliser des secrets distincts.

Pour reprendre une pile monolithique avec des données existantes :

1. Sauvegardez la base d’origine. Arrêtez les applications qui y écrivent
   et laissez MySQL accessible. Relevez le nom du conteneur source.
2. Lancez une pile neuve sous un autre nom et, si nécessaire, un autre port,
   pour préparer les schémas via les deux applications. Par exemple,
   `APP_PORT=18089 docker compose -p gestion-micro up -d --build --wait`.
   Arrêtez ensuite les écritures avec
   `docker compose -p gestion-micro stop frontend backend projects`.
3. Relevez les noms des deux conteneurs MySQL de destination avec
   `docker compose -p gestion-micro ps`. Exécutez
   `sh ci/migrate-projects.sh MYSQL_ORIGINE MYSQL_ORGANISATIONS MYSQL_PROJETS`
   en les remplaçant par les noms réels. L’import conserve les identifiants
   et compare les lignes, leur contenu UTF-8 et les paires d’identifiants des affectations.
4. Si le script échoue, gardez la pile de destination hors service.
   Chaque base a sa transaction d’import. En cas d’import partiel entre les
   bases, recommencez avec des volumes neufs. La pile d’origine reste le
   point de retour. Après succès, relancez les applications de destination et
   comparez les données et les parcours avant d’ouvrir le nouveau port aux utilisateurs.

## K3s et livraison

L’ancien chart peut rendre une livraison historique sans Projets. Pour la
nouvelle livraison, préparez les secrets avec
`sh infra/helm/prepare-lab-secrets.sh staging projects`, puis configurez
`projects.enabled=true` et `projects.image` avec le digest de l’image Projets
signée. Mettez à jour les digests des images déjà présentes avec ceux du même
build, puis réconciliez la révision GitOps dans le laboratoire. Retestez
l’admission avant une promotion. Le déploiement K3s sur des données historiques
demande sa propre répétition de migration et de retour arrière. La procédure
ci-dessus concerne Compose.

Pour démontrer le déploiement indépendant en Compose, relevez les identifiants
avec `docker compose ps -q backend projects`, recréez uniquement Projets avec
`docker compose up -d --build --no-deps projects`, puis comparez les
identifiants et les réponses des deux routes métier. Pour un test
d’indisponibilité en laboratoire, stoppez Projets et vérifiez qu’Entreprises
répond, que Projets retourne 503, puis restaurez le service.
