pipeline {
    agent { label "${params.CI_AGENT_LABEL ?: 'ubuntu-docker'}" }

    parameters {
        booleanParam(name: 'EMAIL_NOTIFICATIONS', defaultValue: false, description: 'Send failures and recoveries to the configured Jenkins recipients')
        string(name: 'CI_AGENT_LABEL', defaultValue: 'ubuntu-docker', description: 'Jenkins agent label')
        booleanParam(name: 'USE_FINAL_SONAR_CREDENTIAL', defaultValue: false, description: 'Use the isolated classroom SonarQube credential')
        booleanParam(name: 'PUBLISH_DOCKER_HUB', defaultValue: false, description: 'Publish signed images after a passing main build')
        string(name: 'DOCKER_HUB_REPOSITORY', defaultValue: 'raghed1/raghedselmi_4actuariat_projetdevops', description: 'Docker Hub account/repository')
    }

    triggers {
        githubPush()
        pollSCM('H/5 * * * *')
    }

    options {
        disableConcurrentBuilds()
        timestamps()
        timeout(time: 65, unit: 'MINUTES')
    }

    environment {
        CI = 'true'
    }

    stages {
        stage('Build and test backend') {
            steps {
                dir('backend') {
                    sh 'sh ./mvnw -B -ntp clean verify'
                }
            }
            post {
                always {
                    junit testResults: 'backend/target/surefire-reports/TEST-*.xml', allowEmptyResults: true
                }
                success {
                    archiveArtifacts artifacts: 'backend/target/backend-*.jar, backend/target/site/jacoco/jacoco.xml',
                                     fingerprint: true
                }
            }
        }

        stage('Build and test Projects service') {
            steps {
                dir('services/projects') {
                    sh 'sh ./mvnw -B -ntp clean verify'
                }
            }
            post {
                always {
                    junit testResults: 'services/projects/target/surefire-reports/TEST-*.xml', allowEmptyResults: true
                }
                success {
                    archiveArtifacts artifacts: 'services/projects/target/projects-service-*.jar, services/projects/target/site/jacoco/jacoco.xml',
                                     fingerprint: true
                }
            }
        }

        stage('Build and test frontend') {
            steps {
                dir('frontend') {
                    sh 'npm ci --no-audit --no-fund'
                    sh 'npm test -- --watch=false --reporters=junit --output-file=unit-test-results/junit.xml'
                    sh 'npm run build'
                }
            }
            post {
                always {
                    junit testResults: 'frontend/unit-test-results/junit.xml', allowEmptyResults: true
                }
            }
        }

        stage('Test incident explanations') {
            steps {
                sh 'python3 -m unittest discover -s mlops -v'
            }
        }

        stage('Test release safeguards') {
            steps {
                sh 'python3 -m unittest discover -s ci -v'
            }
        }

        stage('Test and scan container images') {
            steps {
                dir('security-reports') {
                    deleteDir()
                }
                dir('release-images') {
                    deleteDir()
                }
                dir('frontend') {
                    sh 'npx playwright install chromium --only-shell'
                }
                sh '''
                    set +x
                    export APP_BIND_ADDRESS=127.0.0.1 APP_PORT=0
                    export MYSQL_USER=project_app MYSQL_DATABASE=project_management
                    export MYSQL_PASSWORD="$(openssl rand -hex 24)"
                    export MYSQL_ROOT_PASSWORD="$(openssl rand -hex 24)"
                    compose_project="project-ci-$(openssl rand -hex 8)"

                    export RELEASE_TAG="$compose_project"
                    stack() {
                        docker compose --env-file /dev/null --project-name "$compose_project" \
                            -f compose.yaml -f compose.ci.yaml "$@"
                    }

                    cleanup() {
                        result=$?
                        if [ "$result" -ne 0 ]; then
                            stack ps --all || true
                            stack logs --no-color --tail=100 || true
                        fi
                        if ! stack down --volumes --rmi local && [ "$result" -eq 0 ]; then
                            result=1
                        fi
                        for service in organisations frontend projects; do
                            docker image rm "raghed1/raghedselmi_4actuariat_projetdevops:$service-$RELEASE_TAG" >/dev/null 2>&1 || true
                        done
                        trap - EXIT
                        exit "$result"
                    }

                    trap cleanup EXIT
                    stack build --pull
                    stack up --no-build --wait --wait-timeout 420
                    app_address=$(stack port frontend 80)
                    export E2E_BASE_URL="http://$app_address"
                    npm --prefix frontend run test:e2e
                    stack stop
                    sh ci/scan-images.sh "raghed1/raghedselmi_4actuariat_projetdevops:organisations-$RELEASE_TAG" \
                        "raghed1/raghedselmi_4actuariat_projetdevops:frontend-$RELEASE_TAG" \
                        "raghed1/raghedselmi_4actuariat_projetdevops:projects-$RELEASE_TAG"
                '''
            }
            post {
                always {
                    junit testResults: 'frontend/test-results/junit.xml', allowEmptyResults: true
                    archiveArtifacts artifacts: 'frontend/test-results/**/*.zip', allowEmptyArchive: true
                    archiveArtifacts artifacts: 'security-reports/*', allowEmptyArchive: true, fingerprint: true
                }
                success {
                    archiveArtifacts artifacts: 'release-images/*'
                }
            }
        }

        stage('SonarQube quality gate') {
            steps {
                dir('backend') {
                    withSonarQubeEnv(installationName: 'SonarQube',
                        credentialsId: params.USE_FINAL_SONAR_CREDENTIAL ? 'sonar-final-token' : '') {
                        sh '''
                            set +x
                            export SONAR_TOKEN="$SONAR_AUTH_TOKEN"
                            sh ./mvnw -B -ntp org.sonarsource.scanner.maven:sonar-maven-plugin:5.5.0.6356:sonar \
                                -Dsonar.qualitygate.wait=true -Dsonar.qualitygate.timeout=300
                        '''
                    }
                }
            }
        }

        stage('SonarQube Projects quality gate') {
            steps {
                dir('services/projects') {
                    withSonarQubeEnv(installationName: 'SonarQube',
                        credentialsId: params.USE_FINAL_SONAR_CREDENTIAL ? 'sonar-final-token' : '') {
                        sh '''
                            set +x
                            export SONAR_TOKEN="$SONAR_AUTH_TOKEN"
                            sh ./mvnw -B -ntp org.sonarsource.scanner.maven:sonar-maven-plugin:5.5.0.6356:sonar \
                                -Dsonar.qualitygate.wait=true -Dsonar.qualitygate.timeout=300
                        '''
                    }
                }
            }
        }

        stage('Publish signed Docker Hub images') {
            when {
                expression {
                    params.PUBLISH_DOCKER_HUB && (env.BRANCH_NAME ?: env.GIT_BRANCH) in ['main', 'origin/main']
                }
            }
            steps {
                dir('docker-hub-proof') {
                    deleteDir()
                }
                withCredentials([
                    usernamePassword(credentialsId: 'docker-hub-publisher', usernameVariable: 'DOCKERHUB_USERNAME', passwordVariable: 'DOCKERHUB_TOKEN'),
                    file(credentialsId: 'release-cosign-private-key', variable: 'COSIGN_PRIVATE_KEY'),
                    file(credentialsId: 'release-cosign-public-key', variable: 'COSIGN_PUBLIC_KEY'),
                    string(credentialsId: 'release-cosign-password', variable: 'COSIGN_PASSWORD')
                ]) {
                    sh '''
                        set +x
                        sh ci/publish-docker-hub.sh release-images "$DOCKER_HUB_REPOSITORY" \
                            "jenkins-$BUILD_NUMBER-$GIT_COMMIT" docker-hub-proof
                    '''
                }
                archiveArtifacts artifacts: 'docker-hub-proof/*', fingerprint: true
            }
        }
    }

    post {
        failure {
            notifyBuild('Échec')
        }
        fixed {
            notifyBuild('Retour au succès')
        }
    }
}

def notifyBuild(String outcome) {
    if (params.EMAIL_NOTIFICATIONS) {
        withCredentials([string(credentialsId: 'gestion-notification-recipient', variable: 'BUILD_RECIPIENT')]) {
            emailext(
                to: env.BUILD_RECIPIENT,
                subject: "[${outcome}] ${env.JOB_NAME} #${env.BUILD_NUMBER}",
                body: "Révision ${env.GIT_COMMIT ?: 'indisponible'}\nRésultats et journaux : ${env.BUILD_URL}"
            )
        }
    }
}
