import java.io.BufferedReader;
import java.io.File;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.net.URISyntaxException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.nio.file.StandardCopyOption;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Enumeration;
import java.util.List;
import java.util.jar.JarEntry;
import java.util.jar.JarFile;

/**
 * Lanceur Java de Grabpool (compatible Java 8).
 *
 * Deux modes au choix :
 *   - installation : java -jar grabpool-0.1.jar install [--dir DOSSIER] [--lang CODE]
 *     installe l'application dans un dossier (par défaut %LOCALAPPDATA%\Grabpool
 *     sous Windows, ~/.local/share/grabpool ailleurs) et crée un lanceur.
 *   - portable : java -jar grabpool-0.1.jar portable [--dir DOSSIER] [--lang CODE]
 *     extrait l'application dans un dossier autonome (par défaut ./Grabpool-portable)
 *     puis la lance. Rien n'est écrit ailleurs.
 *
 * Sans argument, une question est posée si une console est disponible ; sinon le
 * mode portable est utilisé. Les autres arguments (web, --version, …) lancent
 * l'application depuis le cache ~/.grabpool/jar-0.1.
 */
public final class GrabpoolLauncher {

    private static final String VERSION = "0.1";
    private static final List<String> LANGUES = Arrays.asList(
            "fr", "en", "es", "it", "pt", "ar", "tr", "az", "tk", "uz",
            "kk", "ky", "tt", "ba", "cv", "sah", "ug", "kaa", "gag", "crh");

    private GrabpoolLauncher() {
    }

    public static void main(String[] args) throws Exception {
        boolean windows = estWindows();
        String mode = null;
        String dossier = null;
        String langue = null;
        boolean lancerApres = true;
        List<String> argsApp = new ArrayList<>();

        int i = 0;
        if (args.length > 0 && (args[0].equals("install") || args[0].equals("portable"))) {
            mode = args[0];
            i = 1;
            while (i < args.length) {
                String a = args[i];
                if (a.equals("--dir") && i + 1 < args.length) {
                    dossier = args[i + 1];
                    i += 2;
                } else if (a.equals("--lang") && i + 1 < args.length) {
                    langue = args[i + 1];
                    i += 2;
                } else if (a.equals("--no-run")) {
                    lancerApres = false;
                    i += 1;
                } else {
                    argsApp.add(a);
                    i += 1;
                }
            }
        } else if (args.length > 0 && (args[0].equals("--help") || args[0].equals("-h") || args[0].equals("help"))) {
            afficherAide();
            return;
        } else if (args.length == 0) {
            if (System.console() != null) {
                mode = demanderMode();
                dossier = demanderDossier(mode, windows);
                langue = demanderLangue();
            } else {
                mode = "portable";
            }
        }

        if (langue != null) {
            langue = langue.trim().toLowerCase();
            if (!LANGUES.contains(langue)) {
                System.err.println("Langue inconnue : " + langue);
                System.err.println("Langues disponibles : " + joindre(LANGUES, ", "));
                System.exit(2);
            }
        }

        if (mode != null) {
            Path base;
            if (dossier != null && !dossier.trim().isEmpty()) {
                base = Paths.get(dossier.trim()).toAbsolutePath().normalize();
            } else if (mode.equals("install")) {
                base = dossierInstallationParDefaut(windows);
            } else {
                base = Paths.get("").toAbsolutePath().resolve("Grabpool-portable");
            }

            List<String> python = trouverPython();
            if (python == null) {
                erreurPython();
            }

            preparerDossier(base, python, langue, mode.equals("portable"));
            if (mode.equals("install")) {
                installerLanceur(base, python, windows);
                System.out.println("Grabpool " + VERSION + " est installé dans : " + base);
                System.out.println("Lanceur : " + base.resolve(windows ? "grabpool.cmd" : "grabpool"));
                System.out.println("Langue de l'interface : " + (langue != null ? langue : "fr"));
                if (windows) {
                    System.out.println("Ajoutez ce dossier à votre PATH pour lancer « grabpool » depuis n'importe où.");
                } else {
                    System.out.println("Ajoutez " + base + " à votre PATH pour lancer « grabpool » depuis n'importe où.");
                }
                if (lancerApres && argsApp.isEmpty()) {
                    return;
                }
            }
            if (lancerApres) {
                if (argsApp.isEmpty()) {
                    argsApp.add("web");
                }
                int code = lancerApplication(python, base.resolve("app"), base.resolve("pylibs"), base.resolve("data"), argsApp);
                System.exit(code);
            }
            return;
        }

        // Mode historique : exécution depuis le cache ~/.grabpool/jar-0.1.
        Path home = Paths.get(System.getProperty("user.home"));
        Path cache = home.resolve(".grabpool").resolve("jar-" + VERSION);
        Path libs = home.resolve(".grabpool").resolve("pylibs");
        extraireApplication(cache);
        List<String> python = trouverPython();
        if (python == null) {
            erreurPython();
        }
        boolean infoSeule = args.length > 0 && (args[0].equals("--version") || args[0].equals("--help") || args[0].equals("-h"));
        if (!infoSeule) {
            assurerOutils(python, libs);
        }
        List<String> argsFinal = new ArrayList<>();
        if (args.length == 0) {
            argsFinal.add("web");
        } else {
            argsFinal.addAll(Arrays.asList(args));
        }
        int code = lancerApplication(python, cache, libs, null, argsFinal);
        System.exit(code);
    }

    private static void afficherAide() {
        System.out.println("Grabpool " + VERSION + " — lanceur Java");
        System.out.println();
        System.out.println("Usage :");
        System.out.println("  java -jar grabpool-" + VERSION + ".jar install  [--dir DOSSIER] [--lang CODE] [--no-run]");
        System.out.println("      Installe Grabpool dans DOSSIER et crée un lanceur.");
        System.out.println("  java -jar grabpool-" + VERSION + ".jar portable [--dir DOSSIER] [--lang CODE]");
        System.out.println("      Extrait Grabpool dans DOSSIER (autonome) et le lance.");
        System.out.println("  java -jar grabpool-" + VERSION + ".jar [arguments de l'application]");
        System.out.println("      Lance l'application (web, --version, …) depuis ~/.grabpool/jar-" + VERSION + ".");
        System.out.println();
        System.out.println("Langues : " + joindre(LANGUES, ", "));
    }

    private static String demanderMode() {
        BufferedReader lecteur = new BufferedReader(new InputStreamReader(System.in));
        while (true) {
            System.out.println("Grabpool " + VERSION + " — choisissez le mode :");
            System.out.println("  1) Installation sur cette machine (lanceur + dossier dédié)");
            System.out.println("  2) Version portable (dossier autonome, rien d'autre n'est modifié)");
            System.out.print("Votre choix [2] : ");
            String ligne = lireLigne(lecteur);
            if (ligne == null || ligne.trim().isEmpty() || ligne.trim().equals("2")) {
                return "portable";
            }
            if (ligne.trim().equals("1")) {
                return "install";
            }
            System.out.println("Réponse invalide.");
        }
    }

    private static String demanderDossier(String mode, boolean windows) {
        BufferedReader lecteur = new BufferedReader(new InputStreamReader(System.in));
        String defaut = mode.equals("install")
                ? dossierInstallationParDefaut(windows).toString()
                : Paths.get("").toAbsolutePath().resolve("Grabpool-portable").toString();
        System.out.print("Dossier (" + defaut + ") : ");
        String ligne = lireLigne(lecteur);
        if (ligne == null || ligne.trim().isEmpty()) {
            return defaut;
        }
        return ligne.trim();
    }

    private static String demanderLangue() {
        BufferedReader lecteur = new BufferedReader(new InputStreamReader(System.in));
        System.out.println("Langues disponibles : " + joindre(LANGUES, ", "));
        System.out.print("Langue de l'interface [fr] : ");
        String ligne = lireLigne(lecteur);
        if (ligne == null || ligne.trim().isEmpty()) {
            return "fr";
        }
        return ligne.trim();
    }

    private static String lireLigne(BufferedReader lecteur) {
        try {
            return lecteur.readLine();
        } catch (IOException e) {
            return null;
        }
    }

    private static Path dossierInstallationParDefaut(boolean windows) {
        if (windows) {
            String local = System.getenv("LOCALAPPDATA");
            if (local != null && !local.trim().isEmpty()) {
                return Paths.get(local).resolve("Grabpool");
            }
            return Paths.get(System.getProperty("user.home")).resolve("Grabpool");
        }
        return Paths.get(System.getProperty("user.home")).resolve(".local").resolve("share").resolve("grabpool");
    }

    private static void erreurPython() {
        System.err.println("Grabpool a besoin de Python 3.11 ou plus récent.");
        System.err.println("Installez Python depuis https://www.python.org/downloads/ puis relancez le JAR.");
        System.exit(1);
    }

    private static boolean estWindows() {
        return System.getProperty("os.name", "").toLowerCase().contains("win");
    }

    private static String joindre(List<String> elements, String separateur) {
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < elements.size(); i++) {
            if (i > 0) {
                sb.append(separateur);
            }
            sb.append(elements.get(i));
        }
        return sb.toString();
    }

    /** Prépare un dossier autonome : app/, pylibs/, data/ et config.json (langue). */
    private static void preparerDossier(Path base, List<String> python, String langue, boolean copierJar)
            throws IOException, InterruptedException {
        Path app = base.resolve("app");
        Path libs = base.resolve("pylibs");
        Path data = base.resolve("data");
        Files.createDirectories(data);
        extraireApplication(app);
        assurerOutils(python, libs);
        ecrireLangue(data, langue);
        if (copierJar) {
            try {
                Path jar = cheminJar();
                Files.copy(jar, base.resolve("grabpool-" + VERSION + ".jar"), StandardCopyOption.REPLACE_EXISTING);
            } catch (Exception ignore) {
                // La copie du JAR est un confort, pas une condition de fonctionnement.
            }
        }
    }

    private static void ecrireLangue(Path data, String langue) throws IOException {
        if (langue == null) {
            return;
        }
        Path config = data.resolve("config.json");
        if (!Files.exists(config)) {
            String contenu = "{\n  \"language\": \"" + langue + "\"\n}\n";
            Files.write(config, contenu.getBytes(StandardCharsets.UTF_8));
        }
    }

    private static void installerLanceur(Path base, List<String> python, boolean windows) throws IOException {
        String commande = joindre(python, " ");
        if (windows) {
            String contenu = "@echo off\r\n"
                    + "set \"GRABPOOL_HOME=%~dp0\"\r\n"
                    + "set \"GRABPOOL_DATA_DIR=%GRABPOOL_HOME%data\"\r\n"
                    + "set \"PYTHONPATH=%GRABPOOL_HOME%app;%GRABPOOL_HOME%pylibs\"\r\n"
                    + "set \"PYTHONUTF8=1\"\r\n"
                    + commande + " -m app %*\r\n";
            Files.write(base.resolve("grabpool.cmd"), contenu.getBytes(StandardCharsets.UTF_8));
        } else {
            String contenu = "#!/bin/sh\n"
                    + "GRABPOOL_HOME=\"$(cd \"$(dirname \"$0\")\" && pwd)\"\n"
                    + "export GRABPOOL_DATA_DIR=\"$GRABPOOL_HOME/data\"\n"
                    + "export PYTHONPATH=\"$GRABPOOL_HOME/app:$GRABPOOL_HOME/pylibs${PYTHONPATH:+:$PYTHONPATH}\"\n"
                    + "export PYTHONUTF8=1\n"
                    + "exec " + commande + " -m app \"$@\"\n";
            Path lanceur = base.resolve("grabpool");
            Files.write(lanceur, contenu.getBytes(StandardCharsets.UTF_8));
            lanceur.toFile().setExecutable(true, false);
        }
    }

    private static int lancerApplication(List<String> python, Path app, Path libs, Path data, List<String> argsApp)
            throws IOException, InterruptedException {
        List<String> commande = new ArrayList<>(python);
        commande.add("-m");
        commande.add("app");
        commande.addAll(argsApp);

        ProcessBuilder pb = new ProcessBuilder(commande);
        pb.directory(app.toFile());
        pb.inheritIO();
        String ancien = System.getenv("PYTHONPATH");
        String chemin = app + File.pathSeparator + libs;
        if (ancien != null && !ancien.isEmpty()) {
            chemin = chemin + File.pathSeparator + ancien;
        }
        pb.environment().put("PYTHONPATH", chemin);
        pb.environment().put("PYTHONUTF8", "1");
        pb.environment().put("PYTHONIOENCODING", "utf-8");
        if (data != null) {
            pb.environment().put("GRABPOOL_DATA_DIR", data.toString());
        }
        Process processus = pb.start();
        return processus.waitFor();
    }

    private static Path cheminJar() throws IOException {
        try {
            return Paths.get(GrabpoolLauncher.class.getProtectionDomain().getCodeSource().getLocation().toURI());
        } catch (URISyntaxException e) {
            throw new IOException("Chemin du JAR invalide", e);
        }
    }

    private static void extraireApplication(Path cache) throws IOException {
        Path marqueur = cache.resolve(".complet");
        if (Files.isRegularFile(marqueur)) {
            return;
        }
        Files.createDirectories(cache);
        try (JarFile jar = new JarFile(cheminJar().toFile())) {
            Enumeration<JarEntry> entrees = jar.entries();
            while (entrees.hasMoreElements()) {
                JarEntry entree = entrees.nextElement();
                String nom = entree.getName();
                if (!nom.startsWith("app/") || nom.endsWith("/")) {
                    continue;
                }
                Path cible = cache.resolve(nom).normalize();
                if (!cible.startsWith(cache)) {
                    continue;
                }
                Files.createDirectories(cible.getParent());
                try (InputStream flux = jar.getInputStream(entree)) {
                    Files.copy(flux, cible, StandardCopyOption.REPLACE_EXISTING);
                }
            }
        }
        Files.write(marqueur, VERSION.getBytes(StandardCharsets.UTF_8));
    }

    private static String lireTout(InputStream flux) throws IOException {
        byte[] tampon = new byte[4096];
        StringBuilder sb = new StringBuilder();
        int n;
        while ((n = flux.read(tampon)) != -1) {
            sb.append(new String(tampon, 0, n, StandardCharsets.UTF_8));
        }
        return sb.toString();
    }

    private static List<String> trouverPython() {
        List<List<String>> candidats = new ArrayList<>();
        String force = System.getenv("GRABPOOL_PYTHON");
        if (force != null && !force.trim().isEmpty()) {
            candidats.add(Arrays.asList(force.trim()));
        }
        if (estWindows()) {
            candidats.add(Arrays.asList("py", "-3"));
            candidats.add(Arrays.asList("python"));
            candidats.add(Arrays.asList("python3"));
        } else {
            candidats.add(Arrays.asList("python3"));
            candidats.add(Arrays.asList("python"));
        }
        for (List<String> candidat : candidats) {
            try {
                List<String> commande = new ArrayList<>(candidat);
                commande.add("-c");
                commande.add("import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)");
                Process p = new ProcessBuilder(commande).redirectErrorStream(true).start();
                lireTout(p.getInputStream());
                if (p.waitFor() == 0) {
                    return candidat;
                }
            } catch (IOException e) {
                // Essaye le candidat suivant.
            } catch (InterruptedException e) {
                Thread.currentThread().interrupt();
                return null;
            }
        }
        return null;
    }

    private static void assurerOutils(List<String> python, Path libs) throws IOException, InterruptedException {
        List<String> test = new ArrayList<>(python);
        test.add("-c");
        test.add("import yt_dlp, gallery_dl");
        ProcessBuilder pbTest = new ProcessBuilder(test);
        pbTest.environment().put("PYTHONPATH", libs.toString());
        pbTest.redirectErrorStream(true);
        Process pTest = pbTest.start();
        lireTout(pTest.getInputStream());
        if (pTest.waitFor() == 0) {
            return;
        }
        System.out.println("Premier lancement : installation de yt-dlp et gallery-dl dans " + libs + " ...");
        Files.createDirectories(libs);
        List<String> install = new ArrayList<>(python);
        install.add("-m");
        install.add("pip");
        install.add("install");
        install.add("--quiet");
        install.add("--disable-pip-version-check");
        install.add("--target");
        install.add(libs.toString());
        install.add("--upgrade");
        install.add("yt-dlp>=2025.1.1");
        install.add("gallery-dl>=1.29");
        ProcessBuilder pb = new ProcessBuilder(install);
        pb.inheritIO();
        Process p = pb.start();
        int code = p.waitFor();
        if (code != 0) {
            System.err.println("Impossible d'installer yt-dlp et gallery-dl (pip a renvoyé " + code + ").");
            System.err.println("Installez-les manuellement : python -m pip install yt-dlp gallery-dl");
            System.exit(1);
        }
    }
}
