pipeline {
    agent { label "${params.CI_AGENT_LABEL ?: 'ubuntu-docker'}" }

    options {
        disableConcurrentBuilds()
        timestamps()
        timeout(time: 40, unit: 'MINUTES')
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

        stage('Build and test frontend') {
            steps {
                dir('frontend') {
                    sh 'npm ci --no-audit --no-fund'
                    sh 'npm test -- --watch=false'
                    sh 'npm run build'
                }
            }
        }

        stage('SonarQube quality gate') {
            steps {
                dir('backend') {
                    withSonarQubeEnv('SonarQube') {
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
                    sh ci/scan-images.sh "$compose_project-backend:latest" "$compose_project-frontend:latest"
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
    }
}
